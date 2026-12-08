"""Calendario 3D premium para o VOX Videos -- construcao, animacao e medicao.

Roda SEMPRE dentro do Blender, nunca pelo Python do sistema:

    blender -b -P calendario.py -- --modo medir  --variante dourado
    blender -b -P calendario.py -- --modo render --variante dourado --clipe entrada

Modos:
    medir   -- monta a cena, projeta a face do texto quadro a quadro e grava o
               JSON. Nao renderiza nada, leva segundos.
    render  -- grava a sequencia PNG com alfa de UM clipe.

Decisoes que estao aqui e nao em outro lugar:

1. A SILHUETA sai das proporcoes do icone que o app ja usa
   (_elementos/icones/calendar.svg): corpo quadrado, cabecalho ocupando o
   terco superior, dois aneis em +-0,444 da meia-largura. Assim o elemento 3D
   e o icone 2D sao reconheciveis como a mesma coisa.

2. A FACE DO TEXTO fica exatamente perpendicular a camera no estado parado, e
   o estado parado NAO gira. So sobe e desce. Um giro de 2 graus ja faria o
   numero desenhado por cima "descolar" da face, porque o app desenha texto
   plano. A vida do loop vem de uma luz que varre o brilho, que nao move
   geometria nenhuma.

3. Os materiais sao OPACOS. Vidro de verdade em Eevee precisa de refracao em
   espaco de tela, que ordena mal quando varias superficies transparentes se
   cruzam, e sujaria o canal alfa -- que e justamente o que o app precisa
   limpo para sobrepor. O ar de vidro vem de verniz, brilho nas arestas e um
   halo de Fresnel na cor do tema. Refracao real fica para a passada em
   Cycles, onde ela e fisica e nao truque.

4. A saida do clipe de saida gira a face para 92 graus: de perfil, um cartao
   fino e praticamente invisivel. Some sem precisar animar transparencia.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

# ====================== geometria, do icone do app =========================
# calendar.svg: rect 18x18 com rx=2, linha do cabecalho em y=9 (terco
# superior), abas em x=8 e x=16 subindo 1 unidade acima do topo.
MEIO = 0.95                      # meia-largura e meia-altura do corpo
PROF = 0.11                      # meia-profundidade
CANTO = 0.16                      # raio do arredondamento
CAB_ALT = (2 * MEIO) / 3          # cabecalho = terco superior
CAB_Z = MEIO - CAB_ALT / 2        # centro do cabecalho
ANEL_X = 0.444 * MEIO             # (8-3)/18 normalizado = 0.444
POSTE_R = 0.062                   # raio do poste
POSTE_ALT = 0.46                  # altura total, metade entra no corpo
POSTE_Z = MEIO + 0.08             # sobra ~0,31 acima do topo

# face do texto: o que sobra abaixo do cabecalho, com margem
FACE_MARGEM_X, FACE_MARGEM_Z = 0.14, 0.12
FACE_TOPO = MEIO - CAB_ALT - FACE_MARGEM_Z
FACE_BASE = -MEIO + FACE_MARGEM_Z
FACE_Z = (FACE_TOPO + FACE_BASE) / 2
FACE_MEIO_X = MEIO - FACE_MARGEM_X
FACE_MEIO_Z = (FACE_TOPO - FACE_BASE) / 2

EXPOSICAO = 0.0
LARG = ALT = 1080
FPS = 30
CAM_DIST = 6.2
CAM_LENTE = 85.0

CLIPES = {
    "entrada": 45,   # 1,5 s
    "parado": 60,    # 2,0 s, loop perfeito
    "saida": 24,     # 0,8 s
}

PALETAS = {
    "dourado": {
        "acento": (1.000, 0.722, 0.247, 1.0),
        "acento_claro": (1.000, 0.878, 0.639, 1.0),
        "metal": (1.000, 0.816, 0.455, 1.0),
        "corpo": (0.639, 0.627, 0.600, 1.0),
        "painel": (0.761, 0.737, 0.690, 1.0),
    },
    "azul": {
        "acento": (0.192, 0.451, 0.953, 1.0),
        "acento_claro": (0.545, 0.714, 1.000, 1.0),
        "metal": (0.820, 0.871, 0.941, 1.0),
        "corpo": (0.616, 0.639, 0.686, 1.0),
        "painel": (0.714, 0.741, 0.792, 1.0),
    },
}


# ============================== utilidades =================================
def limpar_cena() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for colecao in (bpy.data.meshes, bpy.data.materials, bpy.data.objects,
                    bpy.data.lights, bpy.data.cameras, bpy.data.actions):
        for item in list(colecao):
            colecao.remove(item, do_unlink=True)


def fcurves_de(dono) -> list:
    """As fcurves de um objeto, nas duas formas de acao que o Blender tem.

    Da 4.4 em diante a acao pode ser fatiada em camadas e slots, e
    `action.fcurves` volta vazia. As duas formas convivem, entao vale ler as
    duas em vez de apostar na versao.
    """
    ad = getattr(dono, "animation_data", None)
    if not ad or not ad.action:
        return []
    curvas = list(ad.action.fcurves)
    if curvas:
        return curvas
    try:
        for camada in ad.action.layers:
            for faixa in camada.strips:
                saco = faixa.channelbag(ad.action_slot)
                if saco:
                    curvas.extend(saco.fcurves)
    except (AttributeError, TypeError):
        pass
    return curvas


def suavizar(dono, interp: str, easing: str = "EASE_OUT",
             back: float = 1.7) -> None:
    for curva in fcurves_de(dono):
        for ponto in curva.keyframe_points:
            ponto.interpolation = interp
            ponto.easing = easing
            if interp == "BACK":
                ponto.back = back


def auto_smooth(obj) -> None:
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.shade_smooth()
    try:
        bpy.ops.object.shade_auto_smooth(angle=math.radians(35))
    except (AttributeError, RuntimeError):
        pass


def arredondar(obj, largura: float = CANTO, segmentos: int = 5) -> None:
    mod = obj.modifiers.new("Arredondar", "BEVEL")
    mod.width = largura
    mod.segments = segmentos
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(30)
    mod.miter_outer = "MITER_ARC"
    try:
        mod.harden_normals = True
    except AttributeError:
        pass
    auto_smooth(obj)


# =============================== materiais =================================
def _principled(mat):
    return mat.node_tree.nodes["Principled BSDF"]


def _ajustar(nodo, **campos) -> None:
    """Escreve nas entradas que existem nesta versao, ignora as que nao."""
    for nome, valor in campos.items():
        entrada = nodo.inputs.get(nome)
        if entrada is not None:
            entrada.default_value = valor


def halo_fresnel(mat, cor, forca: float = 0.55, expoente: float = 3.0) -> None:
    """Acende as bordas na cor do tema. E o que da o ar de vidro sem vidro.

    Fresnel e alto de raspao e baixo de frente, que e exatamente onde a luz
    escapa numa peca polida. Elevado a uma potencia, o halo fica fino em vez
    de lavar a peca toda.
    """
    nt = mat.node_tree
    peso = nt.nodes.new("ShaderNodeLayerWeight")
    peso.inputs["Blend"].default_value = 0.25
    pot = nt.nodes.new("ShaderNodeMath")
    pot.operation = "POWER"
    pot.inputs[1].default_value = expoente
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = forca
    nt.links.new(peso.outputs["Fresnel"], pot.inputs[0])
    nt.links.new(pot.outputs[0], mul.inputs[0])
    bsdf = _principled(mat)
    alvo = bsdf.inputs.get("Emission Strength")
    if alvo is not None:
        nt.links.new(mul.outputs[0], alvo)
        _ajustar(bsdf, **{"Emission Color": cor})


def material(nome: str, cor, rugosidade: float, metalico: float = 0.0,
             verniz: float = 0.0, halo=None) -> "bpy.types.Material":
    mat = bpy.data.materials.new(nome)
    mat.use_nodes = True
    bsdf = _principled(mat)
    _ajustar(bsdf, **{
        "Base Color": cor,
        "Roughness": rugosidade,
        "Metallic": metalico,
        "IOR": 1.5,
        "Coat Weight": verniz,
        "Coat Roughness": 0.06,
    })
    if halo is not None:
        halo_fresnel(mat, halo)
    return mat


# ============================== construcao =================================
def caixa(nome: str, meio_x: float, meio_y: float, meio_z: float,
          z: float = 0.0, y: float = 0.0):
    bpy.ops.mesh.primitive_cube_add(size=2, location=(0.0, y, z))
    obj = bpy.context.active_object
    obj.name = nome
    obj.scale = (meio_x, meio_y, meio_z)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return obj


def construir(variante: str) -> dict:
    cor = PALETAS[variante]
    pecas = {}

    corpo = caixa("corpo", MEIO, PROF, MEIO)
    arredondar(corpo, CANTO)
    corpo.data.materials.append(
        material("m_corpo", cor["corpo"], 0.16, 0.0, 0.7, halo=cor["acento_claro"]))
    pecas["corpo"] = corpo

    # cabecalho um fio mais grosso que o corpo, para pegar luz na quina
    cab = caixa("cabecalho", MEIO * 0.995, PROF * 1.06, CAB_ALT / 2, z=CAB_Z)
    arredondar(cab, CANTO * 0.72)
    cab.data.materials.append(
        material("m_cabecalho", cor["acento"], 0.17, 0.92, 0.5))
    pecas["cabecalho"] = cab

    # placa onde o texto mora: levemente a frente, para o numero ter casa
    placa = caixa("placa", FACE_MEIO_X + 0.035, PROF * 0.14,
                  FACE_MEIO_Z + 0.030, z=FACE_Z, y=-(PROF + PROF * 0.14) + 0.004)
    arredondar(placa, 0.045, 4)
    placa.data.materials.append(
        material("m_placa", cor["painel"], 0.33, 0.0, 0.35))
    pecas["placa"] = placa

    # O icone do app desenha as abas como dois tracos verticais (M8 2v3), e
    # nao como aneis de espiral. Um anel visto de frente fica de perfil, vira
    # um arame estreito e some em tamanho pequeno; o poste arredondado le bem
    # e e o que o icone 2D ja promete.
    mat_metal = material("m_metal", cor["metal"], 0.17, 1.0, 0.2)
    for lado, sinal in (("e", -1), ("d", 1)):
        bpy.ops.mesh.primitive_cylinder_add(
            radius=POSTE_R, depth=POSTE_ALT, vertices=28,
            location=(sinal * ANEL_X, -PROF * 0.30, POSTE_Z))
        poste = bpy.context.active_object
        poste.name = "poste_" + lado
        poste.data.materials.append(mat_metal)
        mod = poste.modifiers.new("Arredondar", "BEVEL")
        mod.width = POSTE_R * 0.62
        mod.segments = 5
        mod.limit_method = "ANGLE"
        mod.angle_limit = math.radians(30)
        auto_smooth(poste)
        pecas["poste_" + lado] = poste

    # face do texto: nao renderiza, so e medida
    bpy.ops.mesh.primitive_plane_add(size=2, location=(0.0, 0.0, 0.0))
    face = bpy.context.active_object
    face.name = "FACE_TEXTO"
    face.rotation_euler = (math.radians(90), 0.0, 0.0)
    face.scale = (FACE_MEIO_X, FACE_MEIO_Z, 1.0)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    face.location = (0.0, -(PROF + PROF * 0.28) - 0.002, FACE_Z)
    face.hide_render = True
    pecas["face"] = face

    bpy.ops.object.empty_add(type="PLAIN_AXES", location=(0.0, 0.0, 0.0))
    rig = bpy.context.active_object
    rig.name = "RIG"
    for nome, obj in pecas.items():
        obj.parent = rig
        obj.matrix_parent_inverse = rig.matrix_world.inverted()
    pecas["rig"] = rig
    return pecas


def luzes() -> dict:
    def area(nome, loc, energia, tamanho):
        bpy.ops.object.light_add(type="AREA", location=loc)
        obj = bpy.context.active_object
        obj.name = nome
        obj.data.energy = energia
        obj.data.size = tamanho
        # Luz de area emite pelo -Z dela. Alinhar o +Z com a direcao do alvo
        # vira a luz de costas para a peca -- o render sai so com a luz do
        # mundo, cinza-azulado. O eixo a alinhar e o -Z.
        direcao = Vector((0.0, 0.0, 0.0)) - Vector(loc)
        obj.rotation_euler = direcao.to_track_quat("-Z", "Y").to_euler()
        return obj

    def refletor(nome, loc, forca, tamanho, cor_emissao):
        """Painel que o metal reflete e a camera nao ve.

        Metal nao tem cor propria: ele mostra o que esta em volta. Com o
        mundo quase preto, o dourado sai caqui por nao ter o que refletir.
        Estes paineis sao o ambiente -- `visible_camera = False` os tira do
        quadro sem tira-los do reflexo, que e o truque de estudio de sempre.
        """
        bpy.ops.mesh.primitive_plane_add(size=tamanho, location=loc)
        obj = bpy.context.active_object
        obj.name = nome
        direcao = Vector((0.0, 0.0, 0.0)) - Vector(loc)
        obj.rotation_euler = direcao.to_track_quat("Z", "Y").to_euler()
        mat = bpy.data.materials.new("m_" + nome)
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        emi = nt.nodes.new("ShaderNodeEmission")
        emi.inputs["Color"].default_value = cor_emissao
        emi.inputs["Strength"].default_value = forca
        saida = nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(emi.outputs[0], saida.inputs["Surface"])
        obj.data.materials.append(mat)
        for campo in ("visible_camera", "visible_shadow"):
            try:
                setattr(obj, campo, False)
            except AttributeError:
                pass
        return obj

    # Um unico refletor, o de cima: e ele que desenha a faixa de brilho que
    # corre no dourado. Os outros dois viraram o gradiente do mundo logo
    # abaixo -- davam o mesmo ambiente e custavam o dobro do tempo de render,
    # porque painel emissivo e geometria que o amostrador tem de visitar e o
    # mundo e amostrado direto.
    refletor("refletor_topo", (0.0, -3.6, 4.6), 2.5, 9.0,
             (1.0, 0.98, 0.95, 1.0))

    principal = area("luz_principal", (-3.1, -3.4, 3.2), 58.0, 2.0)
    preenche = area("luz_preenche", (3.4, -2.6, -1.4), 14.0, 3.2)
    varredura = area("luz_varredura", (0.0, -1.5, 3.0), 68.0, 0.9)
    # Mundo em gradiente: claro em cima, escuro embaixo. E o ambiente que o
    # metal reflete, e e o que separa dourado de caqui. Com o filme
    # transparente ele nao aparece no quadro, so no reflexo e na luz.
    mundo = bpy.data.worlds.new("mundo")
    bpy.context.scene.world = mundo
    mundo.use_nodes = True
    nt = mundo.node_tree
    fundo = nt.nodes["Background"]
    coord = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    faixa = nt.nodes.new("ShaderNodeMapRange")
    faixa.inputs["From Min"].default_value = -1.0
    faixa.inputs["From Max"].default_value = 1.0
    rampa = nt.nodes.new("ShaderNodeValToRGB")
    rampa.color_ramp.elements[0].position = 0.30
    rampa.color_ramp.elements[0].color = (0.035, 0.040, 0.052, 1.0)
    rampa.color_ramp.elements[1].position = 0.86
    rampa.color_ramp.elements[1].color = (1.000, 0.972, 0.925, 1.0)
    nt.links.new(coord.outputs["Normal"], sep.inputs[0])
    nt.links.new(sep.outputs["Z"], faixa.inputs["Value"])
    nt.links.new(faixa.outputs["Result"], rampa.inputs["Fac"])
    nt.links.new(rampa.outputs["Color"], fundo.inputs["Color"])
    fundo.inputs["Strength"].default_value = 1.15
    return {"principal": principal, "preenche": preenche,
            "varredura": varredura}


def camera():
    bpy.ops.object.camera_add(location=(0.0, -CAM_DIST, 0.0),
                              rotation=(math.radians(90), 0.0, 0.0))
    cam = bpy.context.active_object
    cam.name = "camera"
    cam.data.lens = CAM_LENTE
    cam.data.sensor_fit = "AUTO"
    bpy.context.scene.camera = cam
    return cam


# =============================== animacao ==================================
def animar(clipe: str, rig, luz_varredura) -> int:
    n = CLIPES[clipe]
    cena = bpy.context.scene
    cena.frame_start, cena.frame_end = 1, n

    if clipe == "entrada":
        # chega girando de perfil, passa um fio do ponto e assenta de frente
        rig.rotation_euler = (0.0, 0.0, math.radians(-78))
        rig.scale = (0.70, 0.70, 0.70)
        rig.location = (0.0, 0.0, -0.22)
        rig.keyframe_insert("rotation_euler", index=2, frame=1)
        rig.keyframe_insert("scale", frame=1)
        rig.keyframe_insert("location", index=2, frame=1)
        rig.rotation_euler = (0.0, 0.0, 0.0)
        rig.scale = (1.0, 1.0, 1.0)
        rig.location = (0.0, 0.0, 0.0)
        rig.keyframe_insert("rotation_euler", index=2, frame=n)
        rig.keyframe_insert("scale", frame=n)
        rig.keyframe_insert("location", index=2, frame=n)
        suavizar(rig, "BACK", "EASE_OUT", back=1.7)
        luz_varredura.location.x = -2.6
        luz_varredura.keyframe_insert("location", index=0, frame=1)
        luz_varredura.location.x = 0.0
        luz_varredura.keyframe_insert("location", index=0, frame=n)
        suavizar(luz_varredura, "SINE", "EASE_OUT")

    elif clipe == "parado":
        # So sobe e desce. Seno de periodo igual ao clipe fecha o loop sem
        # emenda: o quadro n+1 seria identico ao quadro 1. Um quadro por
        # chave, para a tabela do JSON ser o proprio movimento e nao uma
        # aproximacao da curva.
        periodo = n / FPS
        for q in range(1, n + 1):
            t = (q - 1) / FPS
            fase = 2 * math.pi * t / periodo
            rig.location = (0.0, 0.0, 0.035 * math.sin(fase))
            rig.keyframe_insert("location", index=2, frame=q)
            luz_varredura.location.x = 2.6 * math.sin(fase)
            luz_varredura.keyframe_insert("location", index=0, frame=q)
        for dono in (rig, luz_varredura):
            for curva in fcurves_de(dono):
                for ponto in curva.keyframe_points:
                    ponto.interpolation = "LINEAR"

    elif clipe == "saida":
        rig.rotation_euler = (0.0, 0.0, 0.0)
        rig.scale = (1.0, 1.0, 1.0)
        rig.location = (0.0, 0.0, 0.0)
        rig.keyframe_insert("rotation_euler", index=2, frame=1)
        rig.keyframe_insert("scale", frame=1)
        rig.keyframe_insert("location", index=2, frame=1)
        # 92 graus = de perfil. Um cartao fino visto de lado desaparece sem
        # precisar animar transparencia.
        rig.rotation_euler = (0.0, 0.0, math.radians(92))
        rig.scale = (0.82, 0.82, 0.82)
        rig.location = (0.0, 0.0, -0.10)
        rig.keyframe_insert("rotation_euler", index=2, frame=n)
        rig.keyframe_insert("scale", frame=n)
        rig.keyframe_insert("location", index=2, frame=n)
        suavizar(rig, "CUBIC", "EASE_IN")

    else:
        raise SystemExit("clipe desconhecido: %s" % clipe)
    return n


# ============================= render / medida =============================
def configurar_render(amostras: int = 64, motor: str = "cycles",
                      nucleos: int = 0, denoise: str = "RGB",
                      porcento: int = 100) -> None:
    """Prepara o render.

    Cycles e o padrao por falta de opcao, nao por escolha: esta maquina nao
    tem OpenGL nem Vulkan 1.2 ("No OpenGL vendor detected"), e Eevee precisa
    de contexto de GPU mesmo sem janela -- ele estoura em
    EXCEPTION_ACCESS_VIOLATION antes do primeiro quadro. Cycles em CPU nao
    depende de GPU nenhuma.
    """
    cena = bpy.context.scene
    r = cena.render
    r.resolution_x, r.resolution_y = LARG, ALT
    r.resolution_percentage = porcento
    r.fps = FPS
    r.film_transparent = True
    r.use_motion_blur = False
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGBA"
    r.image_settings.color_depth = "8"
    r.image_settings.compression = 20
    if nucleos:
        r.threads_mode = "FIXED"
        r.threads = nucleos

    if motor == "eevee":
        for nome in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
            try:
                r.engine = nome
                break
            except TypeError:
                continue
        ee = cena.eevee
        for campo, valor in (("taa_render_samples", amostras),
                             ("use_raytracing", True),
                             ("use_shadows", True),
                             ("use_volumetric_lights", False),
                             ("use_bloom", False)):
            try:
                setattr(ee, campo, valor)
            except (AttributeError, TypeError):
                pass
    else:
        r.engine = "CYCLES"
        c = cena.cycles
        for campo, valor in (
                ("device", "CPU"),
                ("samples", amostras),
                ("use_denoising", denoise != "nenhum"),
                ("denoiser", "OPENIMAGEDENOISE"),
                ("denoising_input_passes", denoise),
                ("use_adaptive_sampling", True),
                ("adaptive_threshold", 0.03),
                # Peca opaca e polida: o que importa e o reflexo. Difusa
                # profunda nao muda nada visivel e custa tempo.
                ("max_bounces", 6),
                ("diffuse_bounces", 2),
                ("glossy_bounces", 2),
                ("transmission_bounces", 2),
                ("volume_bounces", 0),
                ("transparent_max_bounces", 4),
                ("caustics_reflective", False),
                ("caustics_refractive", False),
                ("use_fast_gi", True)):
            try:
                setattr(c, campo, valor)
            except (AttributeError, TypeError):
                pass

    # AgX (padrao da 4.x) e feito para fotografia: ele dessatura o claro e
    # deixaria o dourado barrento. Para um elemento que vai ser sobreposto, a
    # cor tem de sair como foi escrita.
    cena.view_settings.view_transform = "Standard"
    cena.view_settings.look = "None"
    cena.view_settings.exposure = EXPOSICAO


def medir_face(face, cam, quadros: int) -> list:
    """Onde a face do texto cai na imagem, quadro a quadro, em pixels.

    Projeta os 4 cantos reais da malha pela camera. E a unica medida que vale:
    qualquer calculo a parte repetiria a matriz da camera e poderia divergir
    dela.
    """
    from bpy_extras.object_utils import world_to_camera_view

    cena = bpy.context.scene
    tabela = []
    for q in range(1, quadros + 1):
        cena.frame_set(q)
        mundo = [face.matrix_world @ v.co for v in face.data.vertices]
        pontos = []
        for p in mundo:
            u = world_to_camera_view(cena, cam, p)
            pontos.append((u.x * LARG, (1.0 - u.y) * ALT))

        cx = sum(p[0] for p in pontos) / len(pontos)
        cy = sum(p[1] for p in pontos) / len(pontos)
        # ordena em horario a partir do canto superior esquerdo
        pontos.sort(key=lambda p: math.atan2(p[1] - cy, p[0] - cx))
        inicio = min(range(len(pontos)),
                     key=lambda i: pontos[i][0] + pontos[i][1])
        pontos = pontos[inicio:] + pontos[:inicio]

        # a face esta virada para a camera?
        normal = (face.matrix_world.to_3x3() @ Vector((0.0, -1.0, 0.0)))
        normal.normalize()
        para_cam = (cam.matrix_world.translation - face.matrix_world.translation)
        para_cam.normalize()
        encara = normal.dot(para_cam)

        larg = max(p[0] for p in pontos) - min(p[0] for p in pontos)
        alt = max(p[1] for p in pontos) - min(p[1] for p in pontos)
        topo = pontos[0]
        rot = math.degrees(math.atan2(pontos[1][1] - topo[1],
                                      pontos[1][0] - topo[0]))

        tabela.append({
            "q": q,
            "cx": round(cx, 2), "cy": round(cy, 2),
            "larg": round(larg, 2), "alt": round(alt, 2),
            "rot": round(rot, 3),
            "encara": round(encara, 4),
            "visivel": bool(encara > 0.08 and larg > 12.0),
            "cantos": [[round(x, 2), round(y, 2)] for x, y in pontos],
        })
    return tabela


def _ajuste_seno(tabela: list, n: int) -> dict:
    """Descreve o movimento do estado parado como uma expressao de tempo.

    O coeficiente e DEDUZIDO da tabela por minimos quadrados, nunca assumido.
    Na primeira versao eu escrevi `cy_centro + amplitude*sin(...)` de cabeca e
    o sinal saiu trocado: em coordenada de imagem o Y cresce para BAIXO,
    entao seno positivo (peca subindo no mundo) faz `cy` DIMINUIR. O texto
    desenhado por essa formula andava para o lado contrario da peca, com o
    dobro do erro. Deduzindo o coeficiente, o sinal vem junto.

    A conferencia no fim e o que impede isto de sair errado de novo: se a
    expressao nao reproduzir a tabela, o JSON nao e gravado.
    """
    periodo = n / FPS
    centro = sum(x["cy"] for x in tabela) / len(tabela)

    def seno(q: int) -> float:
        return math.sin(2 * math.pi * ((q - 1) / FPS) / periodo)

    num = sum((x["cy"] - centro) * seno(x["q"]) for x in tabela)
    den = sum(seno(x["q"]) ** 2 for x in tabela)
    coef = num / den if den else 0.0

    pior = max(abs(centro + coef * seno(x["q"]) - x["cy"]) for x in tabela)
    if pior > 0.01:
        raise SystemExit(
            "a expressao do estado parado nao reproduz a tabela "
            "(erro de %.3f px): nao vou gravar um JSON que mente" % pior)

    return {
        "tipo": "seno_vertical",
        "formula": "cy(t) = cy_centro + coef_px * sin(2*PI*t/periodo_s)",
        "aviso": "coef_px ja carrega o sinal. E negativo porque o Y da "
                 "imagem cresce para baixo: a peca sobe quando o seno sobe.",
        "periodo_s": round(periodo, 4),
        "cx": tabela[0]["cx"],
        "cy_centro": round(centro, 3),
        "coef_px": round(coef, 3),
        "amplitude_px": round(abs(coef), 3),
        "erro_max_px": round(pior, 4),
        "larg": tabela[0]["larg"],
        "alt": tabela[0]["alt"],
    }


def medir(variante: str, destino: Path) -> None:
    dados = {
        "elemento": "calendario",
        "versao": 1,
        "variante": variante,
        "largura": LARG, "altura": ALT, "fps": FPS,
        "face": {
            "descricao": "Face plana e frontal do calendario. O app desenha o "
                         "texto aqui; o render nao traz numero nenhum.",
            "origem": "canto superior esquerdo da imagem, em pixels",
            "cantos": "4 cantos em ordem horaria a partir do superior esquerdo",
        },
        "texto": {
            "tamanho_sugerido": "0.62 * alt da face",
            "centrar_pela": "tinta, nao pela caixa da fonte",
            "porque":
                "A caixa de uma fonte inclui o espaco do descendente, que "
                "digito nenhum usa. Centrar por ela (y = cy - altura/2) "
                "deixa o numero ALTO. Medido em 08/10/2026 com Montserrat "
                "ExtraBold a 267 px: 15,1 px acima do centro, ou 5,7% do "
                "tamanho da fonte.",
            "no_navegador":
                "measureText() devolve actualBoundingBoxAscent e "
                "actualBoundingBoxDescent, que sao os limites da TINTA. "
                "Centre por eles: y = cy + (ascent - descent) / 2.",
            "no_ffmpeg":
                "drawtext nao expoe a caixa da tinta. Para digitos em "
                "Montserrat ExtraBold, compense: "
                "y = cy - text_h/2 + 0.057*fontsize.",
            "compensacao_ffmpeg": 0.057,
        },
        "clipes": {},
    }
    for clipe, n in CLIPES.items():
        limpar_cena()
        pecas = construir(variante)
        lz = luzes()
        cam = camera()
        configurar_render()
        animar(clipe, pecas["rig"], lz["varredura"])
        tabela = medir_face(pecas["face"], cam, n)
        parado = clipe == "parado"
        dados["clipes"][clipe] = {
            "quadros": n,
            "duracao": round(n / FPS, 4),
            "loop": parado,
            "arquivo": "calendario-%s-%s.webm" % (variante, clipe),
            # No estado parado a face so translada: a altura e a largura sao
            # constantes e o movimento e um seno exato. Quem desenhar o texto
            # pode usar a expressao e dispensar a tabela.
            "movimento": (_ajuste_seno(tabela, n) if parado else None),
            "por_quadro": tabela,
        }
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(dados, indent=2, ensure_ascii=False),
                       encoding="utf-8")
    print("[medir] %s" % destino)
    for clipe, c in dados["clipes"].items():
        m = c["por_quadro"][0]
        print("  %-8s %2d quadros  face %.0fx%.0f px em (%.0f,%.0f)"
              % (clipe, c["quadros"], m["larg"], m["alt"], m["cx"], m["cy"]))


def renderizar(variante: str, clipe: str, pasta: Path,
               amostras: int, so_quadro: int | None,
               motor: str, nucleos: int, denoise: str,
               porcento: int, de: int = 0, ate: int = 0) -> None:
    limpar_cena()
    pecas = construir(variante)
    lz = luzes()
    camera()
    configurar_render(amostras, motor, nucleos, denoise, porcento)
    n = animar(clipe, pecas["rig"], lz["varredura"])

    pasta.mkdir(parents=True, exist_ok=True)
    cena = bpy.context.scene
    cena.render.filepath = str(pasta) + "/"
    if de:
        cena.frame_start = max(1, de)
    if ate:
        cena.frame_end = min(n, ate)
    if so_quadro:
        cena.frame_set(so_quadro)
        cena.render.filepath = str(pasta / ("%04d" % so_quadro))
        bpy.ops.render.render(write_still=True)
        print("[render] quadro %d -> %s" % (so_quadro, pasta))
    else:
        bpy.ops.render.render(animation=True)
        print("[render] %s/%s: %d quadros -> %s" % (variante, clipe, n, pasta))


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(prog="calendario.py")
    ap.add_argument("--modo", choices=("medir", "render"), required=True)
    ap.add_argument("--variante", choices=tuple(PALETAS), required=True)
    ap.add_argument("--clipe", choices=tuple(CLIPES))
    ap.add_argument("--saida", type=Path, required=True)
    ap.add_argument("--amostras", type=int, default=64)
    ap.add_argument("--quadro", type=int, default=0)
    ap.add_argument("--motor", choices=("cycles", "eevee"),
                    default="cycles")
    ap.add_argument("--nucleos", type=int, default=0)
    ap.add_argument("--porcento", type=int, default=100)
    ap.add_argument("--de", type=int, default=0)
    ap.add_argument("--ate", type=int, default=0)
    ap.add_argument("--denoise", default="RGB",
                    choices=("RGB", "RGB_ALBEDO_NORMAL", "nenhum"))
    a = ap.parse_args(argv)
    # O Blender resolve caminho relativo contra o arquivo .blend,
    # nao contra o diretorio de onde foi chamado: sem isto a
    # sequencia foi parar na raiz do C:.
    a.saida = a.saida.resolve()

    if a.modo == "medir":
        medir(a.variante, a.saida)
    else:
        if not a.clipe:
            raise SystemExit("--clipe e obrigatorio no modo render")
        renderizar(a.variante, a.clipe, a.saida, a.amostras,
                   a.quadro or None, a.motor, a.nucleos, a.denoise,
                   a.porcento, a.de, a.ate)


if __name__ == "__main__":
    main()
