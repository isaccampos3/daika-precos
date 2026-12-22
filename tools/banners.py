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


def fundo():
    im = Image.new("RGB", (W, H), BG)
    glow = Image.new("L", (W // 4, H // 4), 0)
    g = ImageDraw.Draw(glow)
    cx, cy = int(W * 0.72 / 4), int(H * 0.40 / 4)
    for r in range(170, 0, -2):
        g.ellipse([cx - r, cy - r, cx + r, cy + r], fill=int(95 * (1 - r / 170) ** 1.6))
    glow = glow.filter(ImageFilter.GaussianBlur(18)).resize((W, H))
    cor = Image.new("RGB", (W, H), OR)
    return Image.composite(cor, im, glow)


def celular(draw, x, y, w):
    """Silhueta genérica de celular (traseira com câmeras), em contorno laranja. Sem marca."""
    h = int(w * 2.05)
    r = int(w * 0.16)
    draw.rounded_rectangle([x, y, x + w, y + h], radius=r, outline=OR, width=6)
    draw.rounded_rectangle([x + 14, y + 14, x + w - 14, y + h - 14], radius=r - 10, outline=(90, 45, 10), width=2)
    bx, by, bw = x + int(w * 0.09), y + int(w * 0.09), int(w * 0.5)
    draw.rounded_rectangle([bx, by, bx + bw, by + bw], radius=int(bw * 0.28), outline=OR2, width=4)
    rr = int(bw * 0.17)
    for cx, cy in [(bx + bw * 0.3, by + bw * 0.3), (bx + bw * 0.3, by + bw * 0.72), (bx + bw * 0.72, by + bw * 0.5)]:
        draw.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=OR, width=5)
        draw.ellipse([cx - rr * 0.45, cy - rr * 0.45, cx + rr * 0.45, cy + rr * 0.45], fill=(40, 40, 44))


def banner(d, esc, caminho, idx):
    it, antes = esc["item"], esc["antes"]
    im = fundo()
    dr = ImageDraw.Draw(im)
    M = 80
    # topo (abaixo da área do perfil do Reels)
    y = 230
    fw = sora(48, 800)
    dr.text((M, y), "Daika", font=fw, fill=INK)
    xw = M + dr.textlength("Daika", font=fw)
    dr.text((xw, y), ".", font=fw, fill=OR)
    dr.text((xw + dr.textlength(".", font=fw) + 12, y), "Importados", font=fw, fill=INK)
    selo = "Baixou o preço" if antes else ("Seminovo com brinde" if it["c"] == "Seminovos" else "Oferta do dia")
    fs = inter(30, 650)
    sw = dr.textlength(selo, font=fs) + 64
    dr.rounded_rectangle([W - M - sw, y - 2, W - M, y + 58], radius=30, fill=OR)
    dr.text((W - M - sw + 32, y + 12), selo, font=fs, fill=(17, 17, 17))

    # ilustração genérica para iPhone
    if it["c"] in ("iPhone", "Seminovos"):
        celular(dr, 640, 400, 300)

    # produto
    y = 470
    cat = "Seminovo" if it["c"] == "Seminovos" else it["c"]
    dr.text((M, y), cat, font=inter(38, 650), fill=OR2)
    y += 70
    larg = 540 if it["c"] in ("iPhone", "Seminovos") else W - 2 * M
    fn, ls = caber(dr, it["n"], "Sora[wght].ttf", 800, 112, larg, 3)
    for l in ls:
        dr.text((M, y), l, font=fn, fill=INK)
        y += int(fn.size * 1.08)
    y += 16
    v = it.get("v", "")
    if v:
        fv, lv = caber(dr, v, "Inter[opsz,wght].ttf", 500, 44, larg, 2)
        for l in lv:
            dr.text((M, y), l, font=fv, fill=MUTED)
            y += int(fv.size * 1.3)

    # bloco de preço
    y = max(y + 50, 1000)
    dr.rounded_rectangle([M - 10, y, W - M + 10, y + 430], radius=44, fill=PANEL, outline=LINE, width=2)
    py = y + 50
    if antes:
        fa = inter(40, 500)
        ta = "de " + brl(antes)
        dr.text((M + 40, py), ta, font=fa, fill=MUTED)
        tw = dr.textlength(ta, font=fa)
        dr.line([M + 40 + dr.textlength("de ", font=fa), py + 26, M + 40 + tw, py + 26], fill=MUTED, width=3)
        badge = "−" + brl(antes - it["p"])
        fb = inter(34, 700)
        bw = dr.textlength(badge, font=fb) + 40
        dr.rounded_rectangle([M + 60 + tw, py - 4, M + 60 + tw + bw, py + 52], radius=26, fill=(60, 30, 8))
        dr.text((M + 80 + tw, py + 6), badge, font=fb, fill=OR2)
        py += 70
    else:
        dr.text((M + 40, py), "por", font=inter(40, 500), fill=MUTED)
        py += 64
    fp = sora(150, 800)
    tp = brl(it["p"])
    while dr.textlength(tp, font=fp) > W - 2 * M - 80 and fp.size > 90:
        fp = sora(fp.size - 8, 800)
    dr.text((M + 40, py), tp, font=fp, fill=INK)
    dr.text((M + 44 + dr.textlength(tp, font=fp) - 4, py + fp.size * 0.62), "", font=inter(36), fill=MUTED)
    py += int(fp.size * 1.12)
    pc = parcela(d, it["p"])
    linha = "no Pix" + (f"  ·  ou {pc[0]}x de {brl(pc[1], True)}" if pc else "")
    dr.text((M + 40, py), linha, font=inter(40, 600), fill=OR2)
    py += 70
    cores = it.get("cores") or []
    if cores:
        tc = "Cores: " + ", ".join(cores) + ("  ·  outras sob consulta" if it.get("outras") else "")
        fc, lc = caber(dr, tc, "Inter[opsz,wght].ttf", 500, 34, W - 2 * M - 80, 2)
        dr.text((M + 40, py), lc[0], font=fc, fill=MUTED)

    # rodapé (acima da área de legenda do Reels)
    y2 = 1500
    fcta = sora(46, 800)
    cta = "Chame no WhatsApp"
    cw = dr.textlength(cta, font=fcta) + 120
    dr.rounded_rectangle([M - 10, y2, M - 10 + cw, y2 + 104], radius=52, fill=OR)
    dr.text((M + 50, y2 + 24), cta, font=fcta, fill=(17, 17, 17))
    fi = inter(36, 600)
    dr.text((M + 10, y2 + 130), WHATS + "  ·  " + SITE, font=fi, fill=INK)
    ref = it.get("ref")
    nota = ("Ref. " + ref + "  ·  " if ref else "") + "Preço de hoje, sujeito a disponibilidade."
    dr.text((M + 10, y2 + 186), nota, font=inter(28, 500), fill=MUTED)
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
