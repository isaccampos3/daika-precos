#!/usr/bin/env python3
"""Banners de promoção da Daika (1080x1920, Reels/Stories) a partir da tabela publicada.

Uso:
  python3 banners.py --novo prices.json --anterior prices_anterior.json --saida pasta [--n 4]

Escolha: as maiores QUEDAS de preço em relação à tabela anterior (iPhone, seminovos, Mac, iPad,
Watch, AirPods), um modelo por banner; se faltar, completa com o melhor preço das linhas mais
procuradas (iPhone mais novo, iPhone 17, seminovo, MacBook, iPad). Visual da landing page:
fundo #0c0c0d, laranja #ff6a00, Sora (títulos) e Inter (texto).
"""
import argparse, json, math, os, re
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1080, 1920
BG = (12, 12, 13)
PANEL = (22, 22, 24)
LINE = (43, 43, 47)
INK = (245, 245, 246)
MUTED = (163, 163, 171)
OR = (255, 106, 0)
OR2 = (255, 138, 61)
FONTS = Path(__file__).parent / "fonts"
WHATS = "(11) 95141-8010"
SITE = "daikaimportados.com.br"
ELEGIVEIS = ["iPhone", "Seminovos", "MacBook", "iPad", "Apple Watch", "AirPods", "Mac mini"]


def fonte(nome, tam, peso):
    f = ImageFont.truetype(str(FONTS / nome), tam)
    try:
        f.set_variation_by_axes([peso] if "Sora" in nome else [14 if tam < 40 else 32, peso])
    except Exception:
        try:
            f.set_variation_by_axes([peso])
        except Exception:
            pass
    return f


def sora(t, p=800):
    return fonte("Sora[wght].ttf", t, p)


def inter(t, p=500):
    return fonte("Inter[opsz,wght].ttf", t, p)


def brl(v, cent=False):
    s = f"{v:,.2f}" if cent else f"{v:,.0f}"
    s = s.replace(",", "X").replace(".", ",").replace("X", ".")
    return "R$ " + s


def chave(i):
    return (i["c"], i["n"], i.get("v", ""), i.get("obs", ""))


def parcela(d, preco):
    taxas = d.get("taxas", {})
    b = next(iter(taxas)) if taxas else None
    if not b:
        return None
    t = taxas[b].get("t", {})
    n = max(int(k) for k in t) if t else 0
    if not n:
        return None
    return n, preco * (1 + float(t[str(n)]) / 100) / n


def escolher(novo, anterior, n=4):
    ant = {chave(i): i for i in (anterior or {}).get("itens", [])}
    itens = [i for i in novo["itens"] if i["c"] in ELEGIVEIS and i.get("p")]
    quedas = []
    for i in itens:
        a = ant.get(chave(i))
        if a and a.get("p") and a["p"] > i["p"]:
            quedas.append((a["p"] - i["p"], i, a["p"]))
    quedas.sort(key=lambda x: -x[0] / x[2])  # maior queda em %
    grupo = lambda c: "iPad/Watch" if c in ("iPad", "Apple Watch", "AirPods") else ("Mac" if c in ("MacBook", "Mac mini") else c)
    ordem = ["iPhone", "Seminovos", "Mac", "iPad/Watch"]
    esc, nomes, usados = [], set(), set()
    for g in ordem:  # um banner por categoria: a maior queda de cada uma
        for d, i, p_ant in quedas:
            if grupo(i["c"]) == g and i["n"] not in nomes:
                esc.append({"item": i, "antes": p_ant}); nomes.add(i["n"]); usados.add(g)
                break
        if len(esc) >= n:
            return esc
    # completa: linhas mais procuradas, na ordem do site (já vem da mais nova para a mais antiga)
    regras = [
        lambda i: i["c"] == "iPhone" and re.search(r"iPhone 18", i["n"]),
        lambda i: i["c"] == "iPhone" and re.search(r"iPhone 17 Pro", i["n"]),
        lambda i: i["c"] == "Seminovos" and re.search(r"iPhone 1[5-7]", i["n"]),
        lambda i: i["c"] == "MacBook",
        lambda i: i["c"] == "iPhone" and re.search(r"iPhone 1[6-7]\b", i["n"]),
        lambda i: i["c"] == "iPad",
        lambda i: i["c"] == "Apple Watch",
    ]
    for r in regras:
        cand = [i for i in itens if r(i) and i["n"] not in nomes and grupo(i["c"]) not in usados]
        if not cand:
            continue
        # menor capacidade do modelo mais novo = preço de entrada
        alvo = cand[0]["n"]
        i = min((x for x in cand if x["n"] == alvo), key=lambda x: x["p"])
        esc.append({"item": i, "antes": None})
        nomes.add(i["n"]); usados.add(grupo(i["c"]))
        if len(esc) >= n:
            break
    if len(esc) < n:  # ainda falta: libera repetir categoria
        for d, i, p_ant in quedas:
            if i["n"] not in nomes:
                esc.append({"item": i, "antes": p_ant}); nomes.add(i["n"])
                if len(esc) >= n:
                    break
    return esc


def quebrar(draw, txt, f, larg):
    linhas, atual = [], ""
    for w in txt.split():
        t = (atual + " " + w).strip()
        if draw.textlength(t, font=f) <= larg or not atual:
            atual = t
        else:
            linhas.append(atual)
            atual = w
    if atual:
        linhas.append(atual)
    return linhas


def caber(draw, txt, nome, peso, tam, larg, max_linhas):
    while tam > 40:
        f = fonte(nome, tam, peso)
        ls = quebrar(draw, txt, f, larg)
        orfa = len(ls) > 1 and len(ls[-1]) <= 2
        if len(ls) <= max_linhas and not orfa and all(draw.textlength(l, font=f) <= larg for l in ls):
            return f, ls
        tam -= 6
    f = fonte(nome, tam, peso)
    return f, quebrar(draw, txt, f, larg)


CORES_RGB = {
    "Preto": (34, 34, 38), "Preto-brilhante": (20, 20, 24), "Titânio-preto": (50, 50, 54), "Prata": (206, 208, 212),
    "Branco": (236, 236, 234), "Titânio-branco": (226, 224, 218), "Estelar": (232, 224, 206), "Bordô": (112, 22, 38),
    "Azul": (62, 92, 140), "Azul-profundo": (36, 52, 92), "Azul-névoa": (150, 172, 196), "Azul-céu": (164, 198, 230),
    "Laranja": (226, 108, 40), "Natural": (184, 176, 162), "Titânio-deserto": (196, 168, 136), "Rosa": (232, 184, 194),
    "Ouro-rosa": (226, 172, 160), "Verde": (150, 176, 150), "Sálvia": (164, 178, 150), "Verde-azulado": (82, 150, 150),
    "Lavanda": (192, 178, 222), "Roxo": (122, 92, 152), "Dourado": (222, 192, 134), "Dourado-claro": (232, 212, 170),
    "Glacier": (184, 212, 230), "Cinza": (112, 112, 118), "Amarelo": (240, 222, 120), "Vermelho": (180, 30, 40),
    "Ultramarino": (70, 80, 200), "Índigo": (72, 72, 132), "Citrus": (222, 222, 104), "Bronze": (162, 112, 72),
    "Night Sky": (30, 32, 44), "Star White": (238, 236, 230),
}


def rgb(nome):
    return CORES_RGB.get(nome, (60, 60, 66))


def _cairo():
    try:
        import cairocffi as cairo
    except ImportError:
        import subprocess, sys
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--break-system-packages", "cairocffi"], check=False)
        import cairocffi as cairo
    return cairo


def _rr(ctx, x, y, w, h, r):
    import math
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    ctx.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    ctx.close_path()


def _lin(cairo, x0, y0, x1, y1, stops):
    g = cairo.LinearGradient(x0, y0, x1, y1)
    for o, c, a in stops:
        g.add_color_stop_rgba(o, c[0] / 255, c[1] / 255, c[2] / 255, a)
    return g


def _mix(c, k):  # k>0 clareia, k<0 escurece
    return tuple(int(v + (255 - v) * k) if k > 0 else int(v * (1 + k)) for v in c)


def _sombra(ctx, cairo, cx, cy, rx, ry, a=0.55):
    g = cairo.RadialGradient(cx, cy, 0, cx, cy, rx)
    g.add_color_stop_rgba(0, 0, 0, 0, a)
    g.add_color_stop_rgba(1, 0, 0, 0, 0)
    ctx.save(); ctx.translate(cx, cy); ctx.scale(1, ry / rx); ctx.translate(-cx, -cy)
    ctx.arc(cx, cy, rx, 0, 6.2832); ctx.set_source(g); ctx.fill(); ctx.restore()


def _celular(ctx, cairo, x, y, w, cor, ang=0.0, frente=False):
    import math
    h = w * 2.06
    r = w * 0.17
    ctx.save()
    ctx.translate(x + w / 2, y + h / 2); ctx.rotate(ang); ctx.translate(-w / 2, -h / 2)
    # moldura metálica
    _rr(ctx, 0, 0, w, h, r)
    ctx.set_source(_lin(cairo, 0, 0, w, h, [(0, _mix(cor, 0.55), 1), (0.5, _mix(cor, -0.25), 1), (1, _mix(cor, 0.35), 1)]))
    ctx.fill()
    m = w * 0.018
    _rr(ctx, m, m, w - 2 * m, h - 2 * m, r - m)
    if frente:
        ctx.set_source(_lin(cairo, 0, 0, w, h, [(0, (14, 14, 16), 1), (1, (8, 8, 10), 1)])); ctx.fill()
        s = w * 0.045
        _rr(ctx, s, s, w - 2 * s, h - 2 * s, r - s)
        ctx.set_source(_lin(cairo, 0, 0, w * 0.4, h, [(0, (255, 138, 61), 1), (0.45, (160, 40, 0), 1), (1, (20, 10, 30), 1)])); ctx.fill()
        # ilha
        _rr(ctx, w * 0.36, h * 0.025, w * 0.28, w * 0.075, w * 0.0375); ctx.set_source_rgb(0, 0, 0); ctx.fill()
        # relógio genérico
        ctx.set_source_rgba(1, 1, 1, 0.92); ctx.select_font_face("sans-serif", 0, 1); ctx.set_font_size(w * 0.2)
        te = ctx.text_extents("10:30"); ctx.move_to(w / 2 - te[2] / 2 - te[0], h * 0.2); ctx.show_text("10:30")
    else:
        ctx.set_source(_lin(cairo, 0, 0, w, h, [(0, _mix(cor, 0.22), 1), (0.55, cor, 1), (1, _mix(cor, -0.18), 1)])); ctx.fill()
        # platô de câmeras
        bx, by, bw = w * 0.07, w * 0.07, w * 0.56
        _rr(ctx, bx, by, bw, bw * 0.98, bw * 0.26)
        ctx.set_source(_lin(cairo, bx, by, bx + bw, by + bw, [(0, _mix(cor, 0.3), 1), (1, _mix(cor, -0.3), 1)])); ctx.fill()
        rr = bw * 0.2
        for cx, cy in [(bx + bw * 0.29, by + bw * 0.28), (bx + bw * 0.29, by + bw * 0.71), (bx + bw * 0.72, by + bw * 0.5)]:
            ctx.arc(cx, cy, rr * 1.12, 0, 6.2832); ctx.set_source_rgba(*[v / 255 for v in _mix(cor, -0.45)], 1); ctx.fill()
            ctx.arc(cx, cy, rr, 0, 6.2832)
            g = cairo.RadialGradient(cx - rr * 0.3, cy - rr * 0.3, rr * 0.1, cx, cy, rr)
            g.add_color_stop_rgb(0, 0.32, 0.34, 0.42); g.add_color_stop_rgb(0.5, 0.06, 0.06, 0.1); g.add_color_stop_rgb(1, 0.02, 0.02, 0.03)
            ctx.set_source(g); ctx.fill()
            ctx.arc(cx - rr * 0.32, cy - rr * 0.32, rr * 0.16, 0, 6.2832); ctx.set_source_rgba(1, 1, 1, 0.55); ctx.fill()
        ctx.arc(bx + bw * 0.74, by + bw * 0.16, bw * 0.06, 0, 6.2832); ctx.set_source_rgba(1, 0.95, 0.85, 0.9); ctx.fill()
    # reflexo diagonal
    ctx.save(); _rr(ctx, 0, 0, w, h, r); ctx.clip()
    ctx.move_to(w * 0.1, 0); ctx.line_to(w * 0.5, 0); ctx.line_to(-w * 0.2, h * 0.7); ctx.line_to(-w * 0.6, h * 0.7); ctx.close_path()
    ctx.set_source_rgba(1, 1, 1, 0.07 if frente else 0.12); ctx.fill(); ctx.restore()
    ctx.restore()
    return h


def _notebook(ctx, cairo, cx, y, w, cor):
    h = w * 0.64
    x = cx - w / 2
    _rr(ctx, x, y, w, h, w * 0.03)
    ctx.set_source(_lin(cairo, x, y, x + w, y + h, [(0, _mix(cor, 0.4), 1), (1, _mix(cor, -0.2), 1)])); ctx.fill()
    m = w * 0.025
    _rr(ctx, x + m, y + m, w - 2 * m, h - 2 * m, w * 0.015); ctx.set_source_rgb(0.04, 0.04, 0.05); ctx.fill()
    s = w * 0.04
    _rr(ctx, x + s, y + s, w - 2 * s, h - 2 * s, w * 0.01)
    ctx.set_source(_lin(cairo, x, y, x + w, y + h, [(0, (255, 138, 61), 1), (0.5, (150, 36, 0), 1), (1, (18, 10, 28), 1)])); ctx.fill()
    # base
    by = y + h
    ctx.move_to(x - w * 0.07, by + w * 0.01); ctx.line_to(x + w * 1.07, by + w * 0.01)
    ctx.line_to(x + w * 1.02, by + w * 0.05); ctx.line_to(x - w * 0.02, by + w * 0.05); ctx.close_path()
    ctx.set_source(_lin(cairo, 0, by, 0, by + w * 0.05, [(0, _mix(cor, 0.5), 1), (1, _mix(cor, -0.35), 1)])); ctx.fill()
    _rr(ctx, cx - w * 0.09, by + w * 0.01, w * 0.18, w * 0.015, w * 0.007); ctx.set_source_rgba(0, 0, 0, 0.25); ctx.fill()
    return h + w * 0.05


def _relogio(ctx, cairo, cx, y, w, cor):
    h = w * 1.2
    x = cx - w / 2
    for yy, hh in [(y - w * 0.55, w * 0.62), (y + h - w * 0.07, w * 0.62)]:
        _rr(ctx, x + w * 0.14, yy, w * 0.72, hh, w * 0.12)
        ctx.set_source(_lin(cairo, x, yy, x + w, yy + hh, [(0, (255, 120, 40), 1), (1, (150, 50, 10), 1)])); ctx.fill()
    _rr(ctx, x, y, w, h, w * 0.26)
    ctx.set_source(_lin(cairo, x, y, x + w, y + h, [(0, _mix(cor, 0.5), 1), (0.5, _mix(cor, -0.2), 1), (1, _mix(cor, 0.3), 1)])); ctx.fill()
    m = w * 0.06
    _rr(ctx, x + m, y + m, w - 2 * m, h - 2 * m, w * 0.21); ctx.set_source_rgb(0.02, 0.02, 0.03); ctx.fill()
    ctx.set_source_rgba(1, 0.55, 0.2, 1); ctx.select_font_face("sans-serif", 0, 1); ctx.set_font_size(w * 0.26)
    te = ctx.text_extents("10:30"); ctx.move_to(cx - te[2] / 2 - te[0], y + h * 0.55); ctx.show_text("10:30")
    _rr(ctx, x + w - w * 0.02, y + h * 0.28, w * 0.07, h * 0.18, w * 0.03); ctx.set_source(_lin(cairo, 0, 0, 1, 0, [(0, _mix(cor, 0.4), 1), (1, _mix(cor, -0.3), 1)])); ctx.fill()
    return h


def _tablet(ctx, cairo, cx, y, w, cor):
    h = w * 1.42
    x = cx - w / 2
    _rr(ctx, x, y, w, h, w * 0.07)
    ctx.set_source(_lin(cairo, x, y, x + w, y + h, [(0, _mix(cor, 0.45), 1), (1, _mix(cor, -0.25), 1)])); ctx.fill()
    m = w * 0.035
    _rr(ctx, x + m, y + m, w - 2 * m, h - 2 * m, w * 0.045)
    ctx.set_source(_lin(cairo, x, y, x + w * 0.6, y + h, [(0, (255, 138, 61), 1), (0.5, (150, 36, 0), 1), (1, (18, 10, 28), 1)])); ctx.fill()
    return h


def _fones(ctx, cairo, cx, y, w, cor=(238, 238, 236)):
    h = w * 0.82
    x = cx - w / 2
    _rr(ctx, x, y, w, h, w * 0.3)
    ctx.set_source(_lin(cairo, x, y, x + w, y + h, [(0, (255, 255, 255), 1), (1, (200, 200, 204), 1)])); ctx.fill()
    ctx.move_to(x + w * 0.05, y + h * 0.36); ctx.line_to(x + w * 0.95, y + h * 0.36)
    ctx.set_source_rgba(0, 0, 0, 0.18); ctx.set_line_width(w * 0.012); ctx.stroke()
    ctx.arc(cx, y + h * 0.62, w * 0.03, 0, 6.2832); ctx.set_source_rgba(0.2, 0.8, 0.3, 0.9); ctx.fill()
    return h


def _headphone(ctx, cairo, cx, y, w, cor):
    """AirPods Max: arco + duas conchas na cor do card."""
    r = w * 0.42
    # arco (headband)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.arc(cx, y + r + w * 0.02, r, 3.25, 6.17)
    ctx.set_source_rgba(*[v / 255 for v in _mix(cor, -0.35)], 1); ctx.set_line_width(w * 0.075); ctx.stroke()
    ctx.arc(cx, y + r + w * 0.02, r, 3.35, 6.07)
    ctx.set_source_rgba(1, 1, 1, 0.22); ctx.set_line_width(w * 0.03); ctx.stroke()
    cw, ch = w * 0.27, w * 0.40
    cy = y + r * 0.95
    for sx in (-1, 1):
        x0 = cx + sx * (r - cw * 0.15) - cw / 2
        # haste
        _rr(ctx, x0 + cw * 0.38, cy - w * 0.08, cw * 0.24, w * 0.12, cw * 0.1)
        ctx.set_source_rgba(0.78, 0.78, 0.80, 1); ctx.fill()
        _rr(ctx, x0, cy, cw, ch, cw * 0.42)
        ctx.set_source(_lin(cairo, x0, cy, x0 + cw, cy + ch, [(0, _mix(cor, 0.45), 1), (1, _mix(cor, -0.3), 1)])); ctx.fill()
        _rr(ctx, x0 + (cw * 0.55 if sx < 0 else 0), cy + ch * 0.12, cw * 0.45, ch * 0.76, cw * 0.2)
        ctx.set_source_rgba(0, 0, 0, 0.25); ctx.fill()
    return ch + r


def fundo_hero(it, cor):
    """Fundo + ilustração do aparelho na cor do card (cairo, antialias)."""
    import math
    cairo = _cairo()
    sf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    ctx = cairo.Context(sf)
    ctx.set_source_rgb(*[v / 255 for v in BG]); ctx.paint()
    cx, cy = W / 2, 620
    g = cairo.RadialGradient(cx, cy, 0, cx, cy, 620)
    g.add_color_stop_rgba(0, 1, 0.42, 0, 0.55); g.add_color_stop_rgba(0.45, 1, 0.42, 0, 0.16); g.add_color_stop_rgba(1, 1, 0.42, 0, 0)
    ctx.set_source(g); ctx.paint()
    # anéis concêntricos sutis
    for k, rr in enumerate(range(240, 820, 95)):
        ctx.arc(cx, cy, rr, 0, 6.2832); ctx.set_source_rgba(1, 0.55, 0.2, 0.10 - k * 0.012); ctx.set_line_width(2); ctx.stroke()
    # faixa diagonal laranja atrás
    ctx.save(); ctx.translate(cx, cy); ctx.rotate(-0.32)
    _rr(ctx, -900, 150, 1800, 70, 0); ctx.set_source_rgba(1, 0.42, 0, 0.18); ctx.fill()
    _rr(ctx, -900, 240, 1800, 18, 0); ctx.set_source_rgba(1, 0.42, 0, 0.12); ctx.fill()
    ctx.restore()
    c = it["c"]
    nome = it["n"]
    if c in ("iPhone", "Seminovos"):
        w = 272
        _sombra(ctx, cairo, cx + 10, 930, 280, 36)
        _celular(ctx, cairo, cx - w - 10, 320, w, cor, ang=-0.12, frente=True)
        _celular(ctx, cairo, cx - 20, 345, w, cor, ang=0.10, frente=False)
    elif c == "MacBook":
        _sombra(ctx, cairo, cx, 900, 400, 34)
        _notebook(ctx, cairo, cx, 470, 720, cor)
    elif c == "Apple Watch":
        _sombra(ctx, cairo, cx, 930, 200, 28)
        _relogio(ctx, cairo, cx, 500, 290, cor)
    elif c == "iPad":
        _sombra(ctx, cairo, cx, 930, 280, 32)
        _tablet(ctx, cairo, cx, 330, 410, cor)
    elif c == "AirPods" and "Max" in nome:
        _sombra(ctx, cairo, cx, 900, 300, 30)
        _headphone(ctx, cairo, cx, 360, 560, cor)
    elif c == "AirPods":
        _sombra(ctx, cairo, cx, 880, 240, 28)
        _fones(ctx, cairo, cx, 520, 400)
    else:
        _sombra(ctx, cairo, cx, 1000, 260, 30)
        _rr(ctx, cx - 260, 700, 520, 180, 46)
        ctx.set_source(_lin(cairo, 0, 700, 0, 880, [(0, _mix(cor, 0.5), 1), (1, _mix(cor, -0.3), 1)])); ctx.fill()
    # degradê para a área de texto
    gg = cairo.LinearGradient(0, 860, 0, 1010)
    gg.add_color_stop_rgba(0, BG[0] / 255, BG[1] / 255, BG[2] / 255, 0); gg.add_color_stop_rgba(1, BG[0] / 255, BG[1] / 255, BG[2] / 255, 0.96)
    ctx.rectangle(0, 860, W, 1060); ctx.set_source(gg); ctx.fill()
    buf = sf.get_data()
    im = Image.frombuffer("RGBA", (W, H), bytes(buf), "raw", "BGRA", 0, 1).convert("RGB")
    return im


def banner(d, esc, caminho, idx):
    it, antes = esc["item"], esc["antes"]
    cores = it.get("cores") or []
    cor = rgb(cores[0]) if cores else (40, 40, 44)
    im = fundo_hero(it, cor)
    dr = ImageDraw.Draw(im)
    M = 80
    # topo
    y = 200
    fw = sora(46, 800)
    dr.text((M, y), "Daika", font=fw, fill=INK)
    xw = M + dr.textlength("Daika", font=fw)
    dr.text((xw, y), ".", font=fw, fill=OR)
    dr.text((xw + dr.textlength(".", font=fw) + 12, y), "Importados", font=fw, fill=INK)
    selo = "Baixou o preço" if antes else ("Seminovo + brinde" if it["c"] == "Seminovos" else "Oferta do dia")
    fs = inter(30, 650)
    sw = dr.textlength(selo, font=fs) + 60
    dr.rounded_rectangle([W - M - sw, y - 4, W - M, y + 56], radius=30, fill=OR)
    dr.text((W - M - sw + 30, y + 10), selo, font=fs, fill=(17, 17, 17))
    # etiqueta de desconto girada sobre a ilustração
    if antes:
        tag = Image.new("RGBA", (300, 300), (0, 0, 0, 0))
        tg = ImageDraw.Draw(tag)
        tg.ellipse([10, 10, 290, 290], fill=OR)
        tg.ellipse([26, 26, 274, 274], outline=(17, 17, 17), width=3)
        f1, f2 = inter(30, 700), sora(54, 800)
        t1, t2 = "economize", brl(antes - it["p"])
        while tg.textlength(t2, font=f2) > 220:
            f2 = sora(f2.size - 4, 800)
        tg.text((150 - tg.textlength(t1, font=f1) / 2, 100), t1, font=f1, fill=(17, 17, 17))
        tg.text((150 - tg.textlength(t2, font=f2) / 2, 140), t2, font=f2, fill=(17, 17, 17))
        tag = tag.rotate(12, resample=Image.BICUBIC)
        im.paste(tag, (W - 330, 330), tag)
    # textos
    y = 965
    cat = "iPhone seminovo" if it["c"] == "Seminovos" else it["c"]
    dr.text((M, y), cat, font=inter(34, 650), fill=OR2)
    y += 52
    fn, ls = caber(dr, it["n"], "Sora[wght].ttf", 800, 90, W - 2 * M, 2)
    for l in ls:
        dr.text((M, y), l, font=fn, fill=INK)
        y += int(fn.size * 1.06)
    v = it.get("v", "")
    if v:
        dr.text((M, y + 14), v, font=inter(38, 500), fill=MUTED)  # folga para as descendentes do nome (pp, g)
        y += 68
    # preço
    y += 18
    if antes:
        fa = inter(40, 500)
        ta = brl(antes)
        y -= 40
        dr.text((M, y + 40), "de", font=fa, fill=MUTED)
        x0 = M + dr.textlength("de ", font=fa)
        dr.text((x0, y + 40), ta, font=fa, fill=MUTED)
        dr.line([x0, y + 66, x0 + dr.textlength(ta, font=fa), y + 66], fill=MUTED, width=3)
        dr.text((x0 + dr.textlength(ta, font=fa) + 18, y + 40), "por", font=fa, fill=MUTED)
        y += 86
    fp = sora(128 if len(ls) < 2 else 104, 800)  # nome em 2 linhas: preço menor, para as cores não encostarem no rodapé
    tp = brl(it["p"])
    while dr.textlength(tp, font=fp) > W - 2 * M - 160 and fp.size > 90:
        fp = sora(fp.size - 8, 800)
    dr.text((M, y), tp, font=fp, fill=INK)
    dr.text((M + dr.textlength(tp, font=fp) + 16, y + fp.size * 0.55), "no Pix", font=inter(38, 600), fill=MUTED)
    y += int(fp.size * 1.1)
    pc = parcela(d, it["p"])
    if pc:
        dr.text((M, y), f"ou {pc[0]}x de {brl(pc[1], True)} no cartão", font=inter(40, 600), fill=OR2)
        y += 66
    # amostras de cor
    if cores:
        x = M
        for c in cores[:4]:
            dr.ellipse([x, y + 6, x + 34, y + 40], fill=rgb(c), outline=(90, 90, 96), width=2)
            x += 46
        tc = ", ".join(cores[:4]) + (" + outras" if it.get("outras") else "")
        dr.text((x + 8, y + 6), tc, font=inter(32, 500), fill=MUTED)
    # rodapé (acima da legenda do Reels)
    y2 = 1610
    dr.line([M, y2 - 26, W - M, y2 - 26], fill=LINE, width=2)
    fcta = sora(40, 800)
    cta = "Chame no WhatsApp"
    cw = dr.textlength(cta, font=fcta) + 100
    dr.rounded_rectangle([M, y2, M + cw, y2 + 88], radius=44, fill=OR)
    dr.text((M + 50, y2 + 20), cta, font=fcta, fill=(17, 17, 17))
    fi = inter(32, 600)
    dr.text((M + cw + 30, y2 + 8), WHATS, font=fi, fill=INK)
    dr.text((M + cw + 30, y2 + 48), SITE, font=inter(28, 500), fill=MUTED)
    ref = it.get("ref")
    nota = ("Ref. " + ref + "  ·  " if ref else "") + "Preço de hoje, sujeito a disponibilidade."
    dr.text((M, y2 + 112), nota, font=inter(26, 500), fill=MUTED)
    im.save(caminho, quality=92)
    return caminho


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--novo", required=True)
    ap.add_argument("--anterior")
    ap.add_argument("--saida", required=True)
    ap.add_argument("--n", type=int, default=4)
    a = ap.parse_args()
    novo = json.load(open(a.novo, encoding="utf-8"))
    ant = json.load(open(a.anterior, encoding="utf-8")) if a.anterior and os.path.exists(a.anterior) else None
    out = Path(a.saida); out.mkdir(parents=True, exist_ok=True)
    data = novo.get("atualizado", "")
    for k, e in enumerate(escolher(novo, ant, a.n), 1):
        nome = re.sub(r"[^\w\- ]", "", e["item"]["n"]).strip().replace(" ", "-")
        p = banner(novo, e, out / f"Banner {k} {nome} {data}.jpg", k)
        print(p, "|", e["item"]["n"], e["item"].get("v", ""), e["item"]["p"], "antes" if e["antes"] else "", e["antes"] or "")


if __name__ == "__main__":
    main()
