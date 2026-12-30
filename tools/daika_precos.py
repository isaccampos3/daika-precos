#!/usr/bin/env python3
"""Daika Importados: compara listas de fornecedores, escolhe o mais barato,
aplica a margem por categoria e gera o prices.json do site + relatório privado.

Uso:
  python3 daika_precos.py --listas DIR --margens margens.json --base prices.json --saida DIR [--data AAAA-MM-DD]

Cada arquivo .txt em --listas é a lista de um fornecedor (nome do arquivo = nome do fornecedor).
"""
import argparse, csv, json, math, re, sys, unicodedata
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from pathlib import Path

CATS = ["iPhone", "Seminovos", "MacBook", "Mac mini", "iMac", "Mac Studio", "iPad", "Apple Watch", "AirPods", "Acessórios", "Carregadores", "Xiaomi", "Drones", "Ray-Ban Meta"]
STORAGE_SIZES = {64, 128, 256, 512, 1024, 2048}

CORES = [  # (regex, nome exibido) - mais específicas primeiro
    (r"bordo|burgund\w*|vinho", "Bordô"),
    (r"glacie\w*|glacial", "Glacier"),
    (r"night sky", "Night Sky"),
    (r"star white", "Star White"),
    (r"jet ?black", "Preto-brilhante"),
    (r"rose gold|rosa gold|ouro rosa", "Ouro-rosa"),
    (r"dark bron\w*|bronze", "Bronze"),
    (r"laranja cosmico|cosmic orange|orange cosmic|orange|laranja", "Laranja"),
    (r"azul profundo|deep blue", "Azul-profundo"),
    (r"azul nevoa|mist blue|azul claro", "Azul-névoa"),
    (r"azul ceu|sky ?blue", "Azul-céu"),
    (r"ultramarino|ultramarine", "Ultramarino"),
    (r"verde azulado|teal", "Verde-azulado"),
    (r"titanio deserto|deserto|desert", "Titânio-deserto"),
    (r"titanio natural|natural", "Natural"),
    (r"titanio preto|black titanium", "Titânio-preto"),
    (r"titanio branco|white titanium", "Titânio-branco"),
    (r"preto espacial|space ?black|meia noite|mi?n?dnight|preto|black|blk", "Preto"),
    (r"estelar|starlight", "Estelar"),
    (r"branco|white|wht", "Branco"),
    (r"cinza espacial|space gr[ae]y|cinza|gr[ae]y|grafite|graphite", "Cinza"),
    (r"prata|silver", "Prata"),
    (r"dourado claro|light gold", "Dourado-claro"),
    (r"dourado|gold", "Dourado"),
    (r"rosa|rose|pink|blush", "Rosa"),
    (r"lavanda|lavender|lavander", "Lavanda"),
    (r"salvia|sage", "Sálvia"),
    (r"verde|green", "Verde"),
    (r"roxo|purple", "Roxo"),
    (r"lilas|lilac", "Lilás"),
    (r"indigo", "Índigo"),
    (r"citrus", "Citrus"),
    (r"amarelo|yellow", "Amarelo"),
    (r"vermelho|red|product red", "Vermelho"),
    (r"azul|blue", "Azul"),
]
USADO = re.compile(r"semi ?novo|seminovo|usado|vitrine|swap|\bcpo\b|recondicionad|open ?box|caixa aberta|bateria|\bbat\b|\b\d{2,3} ?%|grade [abc]\b|\bvitri")


def norm(s):
    s = re.sub(r"[💵💰💸]+", " $", s)  # emoji de dinheiro marca preço (ex.: "Fonte 1ª linha 💵 35")
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.lower().replace("”", '"').replace("''", '"')
    s = re.sub(r"[^a-z0-9$,./+%\"' ]", " ", s)
    s = re.sub(r"\bairpds\b", "airpods", s).replace("darck", "dark").replace("darkbronze", "dark bronze")  # erros de digitação comuns nas listas
    return re.sub(r"\s+", " ", s).strip()


MONEY = re.compile(r"(r?\$\s*)?(?<![\w.,/])(\d{1,3}(?:\.\d{3})+|\d{2,6})(,\d{1,2})?(?![\w/])(?!\s*(?:gb|g\b|tb|mm|w\b|m\b|\"|pol|%))")


def extrair_preco(t):
    cands = []
    for m in MONEY.finditer(t):
        v = int(m.group(2).replace(".", ""))
        cands.append((bool(m.group(1)) or bool(m.group(3)), v, m.span()))
    if not cands:
        return None, t
    com_rs = [c for c in cands if c[0]]
    if com_rs:
        c = com_rs[-1]
    else:
        ok = [c for c in cands if c[1] not in STORAGE_SIZES and c[1] >= 80]
        if not ok:
            return None, t
        c = ok[-1]
    if c[1] < 10:
        return None, t
    a, b = c[2]
    return c[1], (t[:a] + " " + t[b:]).strip()


def armazenamento(t):
    m = re.search(r"\b([12])\s*(?:tb|t)\b", t)
    if m:
        return m.group(1) + " TB"
    m = re.search(r"\b(64|128|256|512)\s*(?:gb|g)?\b", t)
    return (m.group(1) + " GB") if m else None


def cores(t):
    achadas, resto = [], t.replace("-", " ")
    for rx, nome in CORES:
        if re.search(r"\b(?:" + rx + r")\b", resto):
            achadas.append(nome)
            resto = re.sub(r"\b(?:" + rx + r")\b", " ", resto)
    return achadas


def det_airpods(t, sec):
    if not (re.search(r"air ?pods?", t) or sec == "AirPods"):
        return None
    if re.search(r"\b1 ?a? linha|primeira linha", t):
        return None
    if re.search(r"\bmax\b", t):
        # AirPods Max 2 é outro produto (outro preço): card próprio; "Max 1"/"Max" = AirPods Max
        if re.search(r"\bmax\s*2\b", t):
            return "AirPods", "AirPods Max 2", ""
        return "AirPods", "AirPods Max", ""
    m = re.search(r"\bpro\s*(\d)?", t)
    if m:
        return "AirPods", "AirPods Pro " + (m.group(1) or "2"), ""
    m4 = re.search(r"\b([45])\b", t)
    if m4:
        anc = re.search(r"anc|cancelamento|noise|\bcom\b", t)
        return "AirPods", "AirPods " + m4.group(1), "com cancelamento de ruído" if anc else "sem cancelamento de ruído"
    m = re.search(r"\b([23])\b", t)
    return ("AirPods", "AirPods " + m.group(1), "") if m else None


def det_watch(t, sec):
    if not (re.search(r"watch|\baw\b|\bapple (se|s ?\d{1,2}|ultra)\b", t) or sec == "Apple Watch"):
        return None
    mm = re.search(r"\b(38|40|41|42|44|45|46|49)\s*(?:mm?)?\b", t)  # "S12 46M" (MB Shop) = 46 mm
    cel = "GPS + Cellular" if re.search(r"cel|lte|4g|5g|gps ?\+", t) else "GPS"
    v = (mm.group(1) + " mm " if mm else "") + cel
    m = re.search(r"ultra\s*(\d)?", t)
    if m:
        # todo Apple Watch Ultra é GPS + Cellular: lista sem "cellular" (ex.: MELK) cai no mesmo card
        return "Apple Watch", "Apple Watch Ultra " + (m.group(1) or ""), ((mm.group(1) if mm else "49") + " mm GPS + Cellular")
    m = re.search(r"\bse\s*(\d)?\b", t)
    if m:
        return "Apple Watch", ("Apple Watch SE " + (m.group(1) or "")).strip(), v
    m = re.search(r"\b(?:s|series|serie)\s*(\d{1,2})\b", t)
    if m:
        return "Apple Watch", "Apple Watch Series " + m.group(1), v
    return None


def det_mac(t, sec):
    if not (re.search(r"mac ?book|\bmbp\b|\bmba\b|\bmac (air|pro|neo)\b", t) or sec == "MacBook"):
        return None
    if re.search(r"\bneo\b", t):
        tam = re.search(r"\b(13|14|15)\b(?!\s*(?:gb|/|\+))", t)
        rs = re.search(r"\b(8|12|16)\s*(?:gb)?\s*[/+]\s*(256|512|1\s*tb)", t)
        v = (f"{rs.group(1)} GB · " + (rs.group(2) + " GB" if rs.group(2).isdigit() else "1 TB")) if rs else ""
        if not rs:
            ram = re.search(r"\b(8|12|16)\s*gb\b", t)
            ssd = re.search(r"\b(256|512)\s*(?:gb)?\b|\b1\s*tb\b", t)
            if ram and ssd:
                v = f"{ram.group(1)} GB · " + (ssd.group(1) + " GB" if ssd.group(1) else "1 TB")
            elif ssd:
                v = "8 GB · " + (ssd.group(1) + " GB" if ssd.group(1) else "1 TB")
        return "MacBook", 'MacBook Neo 13"', v
    linha = "Pro" if re.search(r"\bpro\b|\bmbp\b", t.replace("m4 pro", "").replace("m5 pro", "")) else "Air"
    chip = re.search(r"\bm([1-9])(?:\s*(pro|max))?\b", t)
    if chip and not chip.group(2) and "maxchip" in t:
        chip = re.search(r"\bm([1-9])(?:\s*(pro|max)|(?=.*max)()())", t + " max") if False else chip
        maxchip = True
    else:
        maxchip = False
    tam = re.search(r"\b(13|14|15|16)\s*(?:\"|'|pol\w*|inch\w*|in\b)", t) or re.search(r"\b(13|14|15|16)\b(?!\s*(?:gb|/|\+))", t)
    ram_ssd = re.search(r"\b(8|16|18|24|32|36|48|64)\s*(?:gb)?\s*[/+]\s*(256|512|1\s*tb|2\s*tb|1t|2t)", t)
    if not ram_ssd:
        ram = re.search(r"\b(8|16|18|24|32|36|48|64)\s*gb\b", t)
        ssd = re.search(r"\b(256|512)\s*(?:gb|ssd)?\b|\b([12])\s*tb\b", t)
    if not chip:
        return None
    if not tam and linha == "Air":
        tam = re.search(r"(13)", "13")  # MacBook Air sem tamanho na lista = 13" (o 15" sempre vem indicado)
    nome = f"MacBook {linha}" + (f' {tam.group(1)}"' if tam else "") + f" M{chip.group(1)}" + (f" {chip.group(2).title()}" if chip.group(2) else (" Max" if maxchip else ""))
    if ram_ssd:
        s = ram_ssd.group(2).replace(" ", "").upper().replace("TB", " TB").replace("1T", "1 TB").replace("2T", "2 TB")
        v = f"{ram_ssd.group(1)} GB · {s if 'TB' in s else s + ' GB'}"
    else:
        partes = []
        if ram:
            partes.append(ram.group(1) + " GB")
        if ssd:
            partes.append((ssd.group(1) + " GB") if ssd.group(1) else (ssd.group(2) + " TB"))
        v = " · ".join(partes)
    return "MacBook", nome, v


def det_mac_desktop(t, sec):
    m = re.search(r"mac ?(mini|studio)|\bimac\b", t)
    if not m:
        return None
    chip = re.search(r"\bm([1-6])(?:\s*(pro|max|ultra))?\b", t)
    nome = ("Mac " + {"mini": "mini", "studio": "Studio"}.get(m.group(1).lower(), m.group(1))) if m.group(1) else "iMac"
    if chip:
        nome += f" M{chip.group(1)}" + (f" {chip.group(2).title()}" if chip.group(2) else "")
    if not m.group(1) and re.search(r"\b24\b\s*(?:\"|pol)", t):
        nome = nome.replace("iMac", 'iMac 24"')
    rs = re.search(r"\b(8|16|24|32|36|48|64)\s*(?:gb)?\s*[/+]\s*(256|512|1\s*tb|2\s*tb)", t)
    v = f"{rs.group(1)} GB · " + (rs.group(2).replace(" ", "").upper().replace("TB", " TB") if "t" in rs.group(2) else rs.group(2) + " GB") if rs else ""
    if not v:
        # "256GB 16RAM", "256GB • 16GB RAM", "16GB 256", "512GB (A3534/.../16GB)"
        ram = re.search(r"\b(8|16|24|32|36|48|64)\s*(?:gb)?\s*ram\b", t) or re.search(r"\b(8|16|24|32|36|48|64)\s*gb\b", t)
        sto = re.search(r"\b(256|512)\s*(?:gb)?\b|\b([12])\s*tb?\b", t)
        if ram and sto:
            v = f"{ram.group(1)} GB · " + (f"{sto.group(1)} GB" if sto.group(1) else f"{sto.group(2)} TB")
    cat_d = "iMac" if nome.startswith("iMac") else ("Mac Studio" if nome.startswith("Mac Studio") else "Mac mini")
    return cat_d, nome, v


def det_ipad(t, sec):
    if not re.search(r"\bipad", t):
        return None
    t_tipo = re.sub(r"\ba1[5-9] pro\b", " ", t)  # "iPad mini A17 Pro": o "Pro" é do chip
    tipo = next((x for x in ("pro", "air", "mini") if re.search(r"\b" + x + r"\b", t_tipo)), "")
    chip = re.search(r"\b(m[1-5]|a1[5-9](?: pro)?)\b", t)
    tam = re.search(r"\b(10\.9|11|12\.9|13)\s*(?:\"|'|pol\w*)?", t)
    ger = re.search(r"\b(\d{1,2})\s*(?:a|ª|th)?\s*(?:geracao|gen)\b", t)
    arm = armazenamento(t)
    cel = "Wi-Fi + Cellular" if re.search(r"cel|lte|5g|4g|chip", t) else "Wi-Fi"
    nome = "iPad" + ((" mini" if tipo == "mini" else " " + tipo.title()) if tipo else "")
    if tam and tipo != "mini":
        nome += f' {tam.group(1)}"'
    if not chip and not tipo and tam and tam.group(1) == "11":
        nome += " A16"  # iPad 11" de entrada = chip A16
    if chip and not tipo and not tam and chip.group(1) == "a16":
        nome += ' 11"'  # "iPad A16" = iPad 11" de entrada (mesmo modelo)
    if chip:
        nome += " " + chip.group(1).upper().replace(" PRO", " Pro")
    elif ger:
        nome += f" {ger.group(1)}ª geração"
    if (nome in ("iPad",) or not chip) and not arm:
        return None  # sem armazenamento nem chip (ex.: "iPad pro 11 preto") não dá card
    return "iPad", nome, ((arm + " ") if arm else "") + cel


def det_iphone(t, sec):
    tem_word = bool(re.search(r"\biphone|\biph\b|\bip\b", t)) or sec == "iPhone"
    if tem_word and re.search(r"\b(duo|dou)\b", t):  # "DOU" = erro de digitação comum (Bakkour)
        return "iPhone", "iPhone Duo", None
    if tem_word and re.search(r"\bfold\b", t):
        return "iPhone", "iPhone Fold", None
    if re.search(r"\biphone ?air\b", t) or (tem_word and re.search(r"\bair\b", t)):
        return "iPhone", "iPhone Air", None
    m = re.search(r"\b(1[1-9])\s*(e\b|pro ?max|promax|\bpm\b|pro\b|plus\b|mini\b)?", t)
    if not m:
        return None
    var = (m.group(2) or "").strip()
    if not var and not tem_word:
        return None
    if not tem_word and var == "e":
        return None
    mapa = {"e": "e", "pro max": " Pro Max", "promax": " Pro Max", "pm": " Pro Max", "pro": " Pro", "plus": " Plus", "mini": " mini"}
    return "iPhone", f"iPhone {m.group(1)}{mapa.get(var, '')}", None


def det_carregador(t, sec):
    if re.search(r"usb ?c ?/ ?(lightning|usb ?c)", t) and not re.search(r"\bfonte\b", t):
        t = "cabo " + t
    if not re.search(r"\bfonte|carregador|charger|\bcabo\b|\bcable\b|adaptador|power ?adapter|magsafe charger|carregador magsafe", t):
        return None
    w = re.search(r"\b(\d{1,3})\s*w\b", t)
    m = re.search(r"\b([12])\s*m(?:etros?)?\b", t)
    if "magsafe" in t and not re.search(r"\bfonte\b", t):
        return "Carregadores", "Carregador MagSafe", (m.group(1) + " m") if m else ""
    if re.search(r"\bcabo\b|\bcable\b", t):
        tipo = "USB-C para Lightning" if "lightning" in t else ("Apple Watch" if "watch" in t else ("USB-C" if re.search(r"usb ?c|tipo c|iphone 1[5-9]", t) else ""))  # cabo do iPhone 15+ = USB-C
        q = " original China" if "china" in t else (" original Apple" if "original" in t else (" primeira linha" if re.search(r"primeira linha|\b1 ?a? linha", t) else ""))
        return "Carregadores", ("Cabo " + tipo).strip() + q, ((m.group(1) + " m") if m else "")
    q = " original China" if "china" in t else (" original Apple" if "original" in t else (" Foxconn" if re.search(r"fox ?co", t) else (" primeira linha" if re.search(r"primeira linha|\b1 ?a? linha", t) else "")))
    tipo = " USB-C" if re.search(r"usb ?c|tipo c", t) else (" USB" if re.search(r"usb|ubs", t) else "")
    if not tipo and w and w.group(1) in ("20", "30", "35"):
        tipo = " USB-C"  # fonte Apple 20W/30W/35W é USB-C ("Fonte 20W" = "Fonte USB-C 20W")
    return "Carregadores", "Fonte" + tipo + (f" {w.group(1)}W" if w else "") + q, ""


def det_acessorio(t, sec):
    if "pencil" in t:
        if re.search(r"\bpro\b", t):
            return "Acessórios", "Apple Pencil Pro", ""
        if re.search(r"usb ?c", t):
            return "Acessórios", "Apple Pencil (USB-C)", ""
        m = re.search(r"\b([12])\b|(\d)\s*(?:a|ª)\s*gera", t)
        return "Acessórios", "Apple Pencil" + (f" {(m.group(1) or m.group(2))}ª geração" if m else ""), ""
    for rx, nome in ((r"magic ?mouse|apple mouse", "Magic Mouse"), (r"magic ?trackpad|\btrackpad", "Magic Trackpad"), (r"magic ?keyboard|teclado magico", "Magic Keyboard"), (r"air ?tag", "AirTag")):
        if re.search(rx, t):
            v = ""
            # Touch ID / teclado numérico são outros produtos (não entram no card do Magic Keyboard simples)
            if nome == "Magic Keyboard" and "ipad" not in t and re.search(r"touch ?id", t):
                nome = "Magic Keyboard com Touch ID" + (" e teclado numérico" if re.search(r"numer", t) else "")
            if nome == "AirTag":
                v = "pacote com 4" if re.search(r"\b4\b|kit|pack|pacote", t) else "unidade"
            if nome == "Magic Keyboard" and "ipad" in t:
                nome = "Magic Keyboard para iPad" + (" Pro" if "pro" in t else (" Air" if "air" in t else ""))
            return "Acessórios", nome, v
    return None


DETS = [det_carregador, det_acessorio, det_airpods, det_watch, det_mac_desktop, det_mac, det_ipad, det_iphone]
SEC_RX = [("Ray-Ban Meta", r"ray ?ban"), ("Carregadores", r"\bfonte|\bcabo\b|carregador"), ("Acessórios", r"pencil|magic|air ?tag"), ("Mac mini", r"mac ?(mini|studio)|\bimac\b"), ("AirPods", r"air ?pods?"), ("Apple Watch", r"watch"), ("MacBook", r"mac ?book"), ("iPad", r"\bipad"), ("iPhone", r"iphone")]


def _titulo(txt):
    esp = {"dji": "DJI", "poco": "POCO", "promax": "Pro Max", "pro": "Pro", "max": "Max", "se": "SE", "rc": "RC", "gt": "GT"}
    out = []
    for w in txt.split():
        if re.fullmatch(r"\d+[gs]", w):
            out.append(w.upper())
        elif w in esp:
            out.append(esp[w])
        elif re.fullmatch(r"[a-z]\d+\w*", w):
            out.append(w.upper())
        else:
            out.append(w[:1].upper() + w[1:])
    return " ".join(out)


def det_xiaomi(t, sec):
    if not re.search(r"\bxiaomi|\bredmi|\bpoco\b", t):
        return None
    m = re.search(r"\b(\d{1,2})\s*/\s*(\d{2,4})\b", t)
    antes = t[:m.start()] if m else t
    depois = t[m.end():] if m else ""
    antes = re.sub(r"^.*?(?=xiaomi|redmi|poco)", "", antes)
    for rx, _ in CORES:
        antes = re.sub(r"\b(?:" + rx + r")\b", " ", antes)
    extra = " ".join(re.findall(r"\b\d+g\b", depois))
    nome = _titulo(re.sub(r"\s+", " ", (antes + " " + extra)).strip())
    if not nome.lower().startswith("xiaomi"):
        nome = "Xiaomi " + nome
    if " Pro" not in nome:  # "4G" só distingue modelo nos Pro (Note 15 Pro 4G x 5G); Redmi 15c 4G = Redmi 15c
        nome = re.sub(r"\s+4G\b", "", nome)
    v = f"{m.group(1)} GB · {m.group(2)} GB" if m else ""
    return "Xiaomi", nome, v


def det_drone(t, sec):
    m = re.search(r"\bdji\b(.*)", t)
    if not m:
        return None
    txt = re.sub(r"[^a-z0-9 ]", " ", "dji" + m.group(1))
    for rx, _ in CORES:
        txt = re.sub(r"\b(?:" + rx + r")\b", " ", txt)
    return "Drones", _titulo(re.sub(r"\s+", " ", txt).strip()), ""


def det_rayban(t, sec):
    m = re.search(r"\brw\s?(\d{4})\b\s*(g\d)?\s*([a-z/]+)?", t)
    if not m:
        return None
    nome = "Ray-Ban Meta" + (f" Gen {m.group(2)[1:]}" if m.group(2) else "")
    v = "RW" + m.group(1) + (f" · {m.group(3).upper()}" if m.group(3) else "")
    return "Ray-Ban Meta", nome, v


NAO_APPLE = re.compile(r"^note\b|ccit|hotwav|realme|huawei|freeclip|samsung|motorola|garmin|backbone|\bjbl\b|\boura\b|\bxbox\b|starlink")
DETS_EXTRA = [det_xiaomi, det_drone, det_rayban]


def tipo_chip(ctx):
    """eSIM = chip virtual (mesma coisa). Chip físico só quando a lista diz físico/Anatel ou "chip" sem "virtual"."""
    if re.search(r"fisico|anatel|nano ?-?sim", ctx):  # nano-SIM = chip físico
        return "chip físico"
    if re.search(r"\be ?sim\b|chip virtual|\bvirtual\b", ctx):
        return "eSIM"
    if re.search(r"\bchip\b", ctx):
        return "chip físico"
    return None


def detectar(t, sec):
    for f in DETS_EXTRA:
        r = f(t, None)
        if r:
            return r
    if NAO_APPLE.search(t):
        return None
    for f in DETS:
        r = f(t, sec if f is det_iphone else None)
        if r:
            cat, nome, v = r
            if cat == "iPhone":
                v = armazenamento(t)
                if not v:
                    return None
            return cat, nome, v
    return None


def _so_cor(t):
    if not cores(t):
        return False
    resto = t
    for rx, _ in CORES:
        resto = re.sub(r"\b(?:" + rx + r")\b", " ", resto.replace("-", " "))
    return not re.search(r"[a-z0-9]", resto)


def _cores_antes_do_preco(texto):
    """True se o fornecedor escreve as cores ANTES da linha que só tem o preço (ex.: HYH)."""
    ant = None
    for bruta in texto.splitlines():
        if not bruta.strip():
            continue
        t = norm(bruta)
        preco, sem = extrair_preco(t)
        if preco is not None and not re.search(r"[a-z]", sem):
            return ant is not None and _so_cor(ant)
        ant = t
    return False


# Mesma cor com nomes diferentes (inglês/português, ou cada fornecedor de um jeito): um nome só por modelo.
SINONIMOS_COR = [
    (r"^iPhone Duo\b", {"Night Sky": "Preto", "Star White": "Branco", "Prata": "Branco"}),
    (r"^iPhone 18 Pro\b", {"Glacier": "Azul", "Branco": "Prata"}),
    (r"^iPhone 17 Pro\b", {"Azul-profundo": "Azul", "Branco": "Prata"}),
    (r"^iPhone Air\b", {"Dourado-claro": "Dourado", "Azul-céu": "Azul", "Prata": "Branco"}),
    (r"^iPhone 17$", {"Prata": "Branco", "Azul-névoa": "Azul", "Sálvia": "Verde", "Lavanda": "Roxo"}),
    (r"^iPhone 16( Plus)?$", {"Ultramarino": "Azul", "Verde-azulado": "Verde"}),
    (r"^MacBook Air.*M5", {"Azul-céu": "Azul", "Branco": "Estelar"}),
    (r"^MacBook Pro", {"Branco": "Prata"}),
    (r"^Mac mini", {"Natural": "", "Prata": "", "Preto": ""}),
    (r"^MacBook Neo", {"Azul": "Índigo", "Verde": "Citrus", "Amarelo": "Citrus"}),
    (r"^iPad (11\" )?A16", {"Branco": "Prata"}),
    (r"^Apple Watch Series 12", {"Dourado": "Dourado-claro"}),
    (r"", {"Night Sky": "Preto", "Star White": "Branco"}),
]


def cor_canonica(nome, cor):
    for rx, mapa in SINONIMOS_COR:
        if re.search(rx, nome) and cor in mapa:
            return mapa[cor]
    return cor


def ler_lista(fornecedor, texto):
    itens, ignoradas, usados = [], [], []
    sec, cab = None, ""
    ultimo = None
    antes = _cores_antes_do_preco(texto)
    pend = []
    pend_cor = []
    obs_cab = ""
    for bruta in texto.splitlines():
        if not bruta.strip():
            continue
        t = norm(bruta)
        if re.search(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b|\bandar\b", t):
            continue
        preco, sem_preco = extrair_preco(t)
        if preco is None:
            if ultimo is not None and ultimo["c"] == "Drones" and bruta.strip().startswith("✔"):
                extra = re.sub(r"[^\wÀ-ÿ ,.+()-]", "", bruta).strip()
                extra = re.sub(r"\(?\s*\bx\s*(\d+)\s*minutos\s*\)?", r" (\1 min)", extra, flags=re.I).replace("  ", " ")
                ultimo["v"] = (ultimo["v"] + " · " if ultimo["v"] else "") + extra
                continue
            if ultimo is not None and re.search(r"garantia expirada", t) and not detectar(sem_preco, None):
                ultimo["obs"] = "Lacrado, garantia Apple expirada"
                continue
            # "COR❌" = esgotado: não é cabeçalho, não muda o modelo atual
            if "❌" in bruta and cab:
                ultimo = None
                continue
            if antes and _so_cor(t):
                pend += [c for c in cores(t) if c not in pend]
                ultimo = None
                continue
            if ultimo is not None and cores(t):
                resto = t
                for rx, _ in CORES:
                    resto = re.sub(r"\b(?:" + rx + r")\b", " ", resto.replace("-", " "))
                if not re.search(r"[a-z0-9]", resto):
                    ultimo["cores"] = sorted(set(ultimo["cores"]) | set(cores(t)))
                    continue
            if USADO.search(t):
                sec, cab, ultimo = None, sem_preco, None
                continue
            r = detectar(sem_preco, None)
            if r:
                sec, cab, ultimo = r[0], sem_preco, None
                pend = []
                pend_cor = []
                # "AIRPODS 3 (Garantia expirada)" no cabeçalho: vale para o item cujo preço vem na linha seguinte
                obs_cab = "Lacrado, garantia Apple expirada" if re.search(r"garantia expirada", t) else ""
                continue
            # cor (com pulseira/tamanho) numa linha e o preço na seguinte (ROSA, MB SHOP: Apple Watch)
            if cab and cores(t) and not USADO.search(t) and not any(re.search(rx, t) for _, rx in SEC_RX):
                pend_cor = cores(t)
                ultimo = None
                continue
            for c, rx in SEC_RX:
                if re.search(rx, t):
                    sec, cab, ultimo = c, sem_preco, None
                    break
            else:
                if "*" in bruta or re.match(r"^[^\w(\[\s]", bruta.strip()):
                    sec, cab, ultimo = None, sem_preco, None
            continue
        if USADO.search(t) or (cab and USADO.search(cab)):
            usados.append(bruta.strip())
            ultimo = None
            continue
        if NAO_APPLE.search(sem_preco):
            ignoradas.append(bruta.strip())
            ultimo = None
            continue
        r = detectar(sem_preco, None) or (detectar(sem_preco, sec) if sec == "iPhone" else None) or (detectar(cab + " " + sem_preco, sec) if cab else None)
        if not r:
            ignoradas.append(bruta.strip())
            ultimo = None
            continue
        cat, nome, v = r
        if cat == "Carregadores" and "china" in cab and "original" in sem_preco and "China" not in nome:
            nome = nome.replace(" original Apple", "") + " original China"
        elif cat == "Carregadores" and re.search(r"\boriginai?s\b", cab) and "original" not in nome and "primeira" not in nome:
            nome += " original Apple"  # MELK: cabeçalho "CABOS ORIGINAIS" vale para os cabos abaixo
        if cat == "iPhone":
            sim = None
            for ctx in (sem_preco, cab):
                sim = tipo_chip(ctx)
                if sim:
                    break
            if sim:
                v = f"{v} · {sim}"
        cs = cores(sem_preco) or (pend if antes else []) or pend_cor
        pend = []
        pend_cor = []
        ultimo = {"forn": fornecedor, "c": cat, "n": re.sub(r"\s+", " ", nome).strip(), "v": v or "", "cores": list(cs), "custo": preco, "linha": bruta.strip()}
        if obs_cab:
            ultimo["obs"] = obs_cab
            obs_cab = ""
        itens.append(ultimo)
        if antes:
            ultimo = None
    return itens, ignoradas, usados


def chave_margem(cat, nome):
    if cat == "iPhone":
        g = re.search(r"iPhone (\d{2})", nome)
        return "iPhone 15 ou anterior" if g and int(g.group(1)) < 16 else "iPhone 16 ao 18"
    if cat in ("Mac", "Mac mini", "iMac", "Mac Studio"):
        return "MacBook"
    if cat == "iPad":
        return "iPad Air/Pro/mini" if re.search(r"\b(Air|Pro|mini)\b", nome) else "iPad (linha de entrada)"
    if cat == "Apple Watch":
        return "Apple Watch Ultra" if "Ultra" in nome else "Apple Watch (demais)"
    return cat


# ---------------------------------------------------------------------------
# Normalização de FORMATO das listas (não muda valores). Aplicada antes da leitura.
SEP = re.compile(r"^\s*[━—\-_=⸻.·•\s]{4,}\s*$")


def _drop(lines, pad, n):
    out, skip = [], 0
    for l in lines:
        if skip:
            skip -= 1
            continue
        if re.search(pad, re.sub(r"^[^\w(]+", "", l.strip()), re.I):
            skip = n
            continue
        out.append(l)
    return out


def _modelo_sub(texto):
    """MELK: "✨ IPHONE 18 PRO MAX" numa linha e "🔹 256GB" (ou "🔹 42MM", "🔹 512GB • 16GB RAM") na seguinte:
    cada "🔹" vira um cabeçalho completo (modelo + variação). Seções "TABLETES/APARELHOS <marca>" que não são
    Xiaomi ficam fora; nas de Xiaomi cada "Cor — R$" vira uma linha completa (XIAOMI modelo RAM/armazenamento cor preço).
    "Cor (2) — R$" : o (2) é a quantidade em estoque, não faz parte do nome."""
    if "✨" not in texto or "🔹" not in texto:
        return texto
    out, modelo, pular, xiaomi, bloco_fora = [], None, False, False, False
    for l in texto.splitlines():
        s = l.strip()
        sec = re.match(r"^[^\w\s]+\s*(TABLETES|APARELHOS|IPHONES|IPADS|MACBOOKS|AIRPODS|APPLE WATCH|RAY-BAN)\b(.*)$", s, re.I)
        if sec and not s.startswith("✨"):  # "✨ APPLE WATCH S11" é modelo (com "🔹 46MM" embaixo), não seção
            pular = sec.group(1).upper() in ("TABLETES", "APARELHOS") and "XIAOMI" not in s.upper()
            xiaomi = "XIAOMI" in s.upper()
            modelo, bloco_fora = None, False
            out.append(l); continue
        if pular:
            continue
        if SEP.match(s):
            modelo, bloco_fora, pular, xiaomi = None, False, False, False
            out.append(l); continue
        s = re.sub(r"\s*\(\d+\)\s*(?=[—-]\s*R\$)", " ", s)
        if s.startswith("✨") and extrair_preco(norm(s))[0] is None:
            modelo = s.lstrip("✨").strip()
            bloco_fora = bool(re.search(r"(?i)smart fol|smart keyboard|pencil com adaptador", modelo))
            if bloco_fora or xiaomi:
                continue
            out.append(l); continue
        if bloco_fora:
            continue
        if xiaomi and modelo and extrair_preco(norm(s))[0] is not None:
            m = re.sub(r"(?i)(\d+)\s*ram\s*/\s*(\d+)\s*(gb|tb)", r"\1/\2", modelo)
            out.append(f"XIAOMI {m} {s}"); continue
        if s.startswith("🔹") and modelo and extrair_preco(norm(s))[0] is None:
            sub = s.lstrip("🔹").strip()
            base = re.sub(r"(?i)\s*[—-]?\s*\d{2}\s*mm\b", "", modelo) if re.search(r"(?i)\d{2}\s*mm\b", sub) else modelo
            out.append(f"{base} {sub}"); continue
        out.append(s if s != l.strip() else l)
    return "\n".join(out)


def _drop_bloco(lines, pad):
    """tira o cabeçalho e as linhas seguintes até a próxima linha em branco (teclados/capas de iPad não vão ao site)"""
    out, dentro, viu = [], False, False
    for l in lines:
        st = l.strip()
        if not dentro and re.search(pad, re.sub(r"^[^\w(]+", "", st), re.I):
            dentro, viu = True, False
            continue
        if dentro:
            if not st:
                if viu:
                    dentro = False
                    out.append(l)
                continue
            viu = True
            continue
        out.append(l)
    return out


def normalizar(texto):
    texto = _modelo_sub(texto)
    # TM: "MACBOOK MINI M6" = Mac mini M6
    texto = re.sub(r"(?i)mac ?book mini", "MAC MINI", texto)
    # MB SHOP: "🤖ROBÔ VACUM H50 PRO" (seção de Xiaomi) = robô aspirador Xiaomi, mesmo card do "ROBO XIAOMI H50 PRO"
    texto = re.sub(r"(?im)^(\W*)rob[oô]\u0302?\s+vacc?uu?m\s+(?!xiaomi)", r"\1ROBO XIAOMI ", texto)
    # MB SHOP: "{3.050.00}" = R$ 3.050,00 (o ".00" não pode virar parte do nome)
    texto = re.sub(r"(?<![\d.,])(\d{1,3}\.\d{3})\.(\d{2})(?![\d.,])", r"\1,\2", texto)
    # INFINITY: "💰 Atacado: R$770 | Varejo: R$770" = custo é o atacado
    texto = re.sub(r"(?i)atacado\s*:\s*(R\$\s*[\d.,]+)\s*\|?\.?\s*varejo\s*:\s*R\$\s*[\d.,]+", r"\1", texto)
    # BOB: "🖤MINDNIGHT 💰" + linha "14.499 R$" = mesma linha
    texto = re.sub(r"💰[ \t]*\n\s*(\d{1,2}[.,]\d{3}(?:,\d{2})?\s*R\$)", r"💰 \1", texto)
    # MB SHOP: "{2,700,00}" = 2.700,00 ; cor numa linha e "{preço}" sozinho na linha seguinte = mesma linha
    texto = re.sub(r"\{(\d{1,2}),(\d{3}),(\d{2})\}", r"{\1.\2,\3}", texto)
    texto = re.sub(r"(?m)^([^\d\n{}]*[A-Za-zÀ-ÿ][^\d\n{}]*?)[ \t]*\n[ \t]*(\{\d[\d.,]*\})[ \t]*$", r"\1 \2", texto)
    t = texto.replace("🇺🇸", " esim ")
    # milhar com vírgula: 14,499 -> 14.499 ; 10,100.00 -> 10.100,00 ; 600.00 -> 600,00
    t = re.sub(r"(?<![\d.,])(\d{1,3}),(\d{3})\.(\d{2})(?!\d)", r"\1.\2,\3", t)
    t = re.sub(r"(?<![\d.,])(\d{1,3}),(\d{3})(?![\d,.])", r"\1.\2", t)
    t = re.sub(r"(?<![\d.,])(\d{2,3})\.00(?!\d)", r"\1,00", t)
    # ano/modelo não são preço
    t = re.sub(r"(?im)^\s*ano\s*20\d\d\s*$\n?", "", t)
    t = re.sub(r"(?im)^\s*modelo\s*a?\d{3,5}\s*$\n?", "", t)
    # Ray-Ban: "T 150 - S 50" = tamanho da armação (ponte/lente), não é preço
    t = re.sub(r"(?im)^\s*T\s*\d{2,3}\s*-\s*S\s*\d{2,3}\s*$\n?", "", t)
    # cor colada no preço: GLACIER8.720 -> GLACIER 8.720 (mas não o código Ray-Ban "RW4006")
    t = re.sub(r"(?m)(?<!\b[Rr])([A-Za-zÀ-ÿ])(\d{1,2}\.\d{3}(?:,\d{2})?|\d{4,5})(\s*(?:\(\d+\))?\s*$)", r"\1 \2\3", t)
    t = re.sub(r"(\s+|(?<=\}))202[3-7](?=5G)", " ", t)
    # AirTag unidade x pacote
    t = re.sub(r"(?i)air ?tag( 2 ?gera[cç][aã]o| 2(?= \d))? ?(pack 1|1 ?pack|com 1)\b", "AIRTAG unidade", t)
    t = re.sub(r"(?i)air ?tag( 2 ?gera[cç][aã]o| 2(?= \d))? ?(pack 4|4 ?pack|com 4 pack|com 4|\(4 ?pack\))", "AIRTAG pacote com 4", t)
    t = re.sub(r"(?im)^(\W*)remi ", r"\1REDMI ", t)
    # M.M: "CABO GOLD CB-240 ... • 60": o preço é o que vem depois do "•" (o código do modelo não é preço)
    t = re.sub(r"(?m)\s•\s*(\d{1,3}(?:\.\d{3})*)\s*$", r" R$ \1", t)
    # cor "SKY" sozinha (HYH) = Sky Blue
    t = re.sub(r"(?im)^(\W*)sky\s*$", r"\1SKY BLUE", t)
    # HYH: "APPLE WATCH SE 44MM GPS" + linha "3 GERAÇÃO" = SE 3
    t = re.sub(r"(?im)^(.*watch se)(\b.*)\n\s*\*?(\d)\s*gera[cç][aã]o\s*$", r"\1 \3\2", t)
    # MELK: "MACBOOK NEO (A18 PRO) 13”" + linha em branco + "8 RAM/256GB SSD" = um cabeçalho só
    t = re.sub(r"(?im)^(.*mac ?book.*)\n\s*\n?(\s*\d{1,2}\s*RAM\s*/\s*\d+\s*(?:GB|TB)\b.*)$", r"\1 \2", t)
    # BOB: "MACBOOK PRO M5 | 16” | 36GB-RAM | 2TB GB (CHIP-MAX)" = M5 Max (idem CHIP-PRO = M5 Pro)
    t = re.sub(r"(?im)^(.*mac.*?\bM\d)(?!\s*(?:pro|max)\b)(.*\(\s*chip[\s-]*(pro|max)\s*\).*)$", lambda m: f"{m.group(1)} {m.group(3).upper()}{m.group(2)}", t)
    # iPad "T11" = 11 polegadas (Mega Center)
    t = re.sub(r"(?im)^(.*ipad.*)$", lambda m: re.sub(r"(?i)\bT(1[13])\b", r'\1"', m.group(1)), t)
    # MacBook "T14 16 RAM" = 14 polegadas, 16 GB
    t = re.sub(r"(?im)^(.*mac.*)$", lambda m: re.sub(r"(?i)\b(\d{1,2}) ?ram\b", r"\1GB", re.sub(r"(?i)\bT(1[3-6])\b", r'\1"', m.group(1))), t)
    t = re.sub(r"(?im)^(.*mac.*)$", lambda m: re.sub(r"(?i)\b(8|16|18|24|32|36|48|64|96)\s?G\b", r"\1GB", m.group(1)), t)
    # IMAX: "MACBOOK AIR M5 512 (16)" = 16 GB de RAM, não 16 polegadas
    t = re.sub(r"(?im)^(.*mac ?book.*)$", lambda m: re.sub(r"\(\s*(8|16|18|24|32|36|48|64)\s*\)", r" \1GB ", m.group(1)), t)
    # "AirPods Pro 31500" = AirPods Pro 3 por 1500
    t = re.sub(r"(?im)(air ?pods pro) ?3(\d{3,4})\s*$", r"\1 3 \2", t)
    # iPhone escrito junto: 18PROMAX -> 18 PRO MAX
    t = re.sub(r"(?i)\b(1[1-8])\s*pro\s*max\b", r"\1 PRO MAX", t)
    t = re.sub(r"(?i)\b(1[1-8])pro\b", r"\1 PRO", t)
    lines = [re.sub(r"(?<!\d)202[3-7](?!\d)(?=[^\w]*(5G)?[^\w]*$)", "", l) for l in t.splitlines()]
    # blocos que não são do site e confundem a leitura
    lines = _drop(lines, r"^(EARDOTS|HOLLYLAND|CAIXA FECHADA)|Apple Pencil (1 )?com Adaptador", 1)
    lines = _drop_bloco(lines, r"^TECLADO M[AÁ]GICO PARA IPAD|^SMART KEYBOARD|^SMART F[OÓ]LIO|^MAGIC KEYBOARD\s*(?:PARA\s*)?(?:IPAD|1[13]\b)")
    out, cortar, xiaomi, mil = [], False, False, False
    for i, l in enumerate(lines):
        st = l.strip()
        n = norm(st)
        if SEP.match(st) or not st:
            cortar = False
            if st:
                xiaomi = False
            out.append(l); continue
        # réplicas ("linha premium") e clones (CCIT) ficam fora até o próximo separador
        if re.search(r"^linha premium|\bccit\b", n):
            cortar = True
        if cortar:
            continue
        # pulseira milanesa solta ("MILENESA" sem preço): as cores seguintes são outra variante
        # (relógio + pulseira milanesa) e inflariam o card; ficam fora até o próximo modelo
        if re.match(r"^mil[ae]n[ae]s[ae]s?$", n):
            mil = True
            continue
        if mil:
            if re.search(r"watch|iphone|ipad|macbook|airpods|\bultra\b|\bs\d{1,2}\b|\bse\b", n):
                mil = False
            else:
                continue
        preco, _ = extrair_preco(n)
        # seção Xiaomi: cabeçalho com xiaomi/redmi/poco/mi sem preço
        if preco is None and re.search(r"^(xiaomi|redmi|poco|mi)\b", n) and not re.search(r"\d", n):
            xiaomi = True
        elif preco is None and not re.search(r"\d", n) and not cores(n) and len(n) < 30 and xiaomi:
            xiaomi = False
        if xiaomi or re.search(r"\b(xiaomi|redmi|poco)\b", n):
            l = re.sub(r"(?i)^(\s*)(note \d)", r"\1Redmi \2", l)
            l = re.sub(r"(?i)^(\s*)(a3x|a5|a7) ", r"\1Redmi \2 ", l)
            l = re.sub(r"(?i)^(\s*)remi ", r"\1REDMI ", l)
            l = re.sub(r"(?i)^(\s*)mi pad", r"\1Xiaomi Pad", l)
            l = re.sub(r"(?i)^(\s*)mi (\d)", r"\1Xiaomi \2", l)
            l = re.sub(r"(?i)(\d+)\s*gb\s*/\s*(\d+)\s*gb", r"\1/\2", l)
            l = re.sub(r"(?i)\b(\d{1,2})\s*/\s*(\d{2,4})\s*gb\b", r"\1/\2", l)  # INFINITY: "3/64GB"
            l = re.sub(r"(?i)\b(\d+)/(\d+)g\b", r"\1/\2", l)
            l = re.sub(r"(?i)\b(\d{2,4})\s*gb\s+(\d{1,2})\s*ram\b", r"\2/\1", l)
        # Apple Watch sem a palavra "watch"
        l = re.sub(r"(?i)^(\W*)(serie |series )?((s\d{1,2}|se ?\d?|ultra ?\d?) \d{2} ?mm)", r"\1APPLE WATCH \3", l)
        # iPhone sem a palavra "iphone": "13 128G CPO 2.850$" -> cabeçalho + preço
        # (M.M seminovos: "🇺🇸15 128G 2.850$" chega aqui como " esim 15 128G 2.850$")
        m = re.match(r"(?i)^(\W*)(esim\s+)?(1[1-8]e?(?: (?:pro max|pro|plus|max|air))? \d{2,4}\s*(?:g|gb|t|tb)\b[^\d$]*?)\s*(?:r\$\s*)?(\d{1,2}\.\d{3}(?:,\d{2})?)\s*\$?\s*$", l)
        if m:
            out.append("IPHONE " + m.group(3).strip() + (" esim" if m.group(2) else "")); out.append(m.group(4)); continue
        if re.match(r"(?i)^\W*1[1-8]e? ((pro|air|plus|max)\b|\d{2,4}\s*(gb|g|tb|t)\b)", l) and preco is None:
            l = re.sub(r"(?i)^(\W*)", r"\1IPHONE ", l, count=1)
        out.append(l)
    # junta cabeçalhos quebrados em várias linhas (RED CELL / TM): modelo + armazenamento + origem
    res = []
    for l in out:
        n = norm(l.strip())
        # HYH: "MAC (M5 PRO CHIP)" = MacBook Pro; a linha de especificação "18C CPU/20C GPU/24GB/1T 16\"" vai junto do cabeçalho
        l = re.sub(r"(?i)^(\W*)MAC\s*\((\s*M\d\s+(?:PRO|MAX))", r"\1MACBOOK PRO (\2", l)
        if res and re.match(r"^\d{1,2}\s*c\s*cpu\b", n):
            prev = norm(res[-1].strip())
            if extrair_preco(prev)[0] is None and re.search(r"\bmac", prev):
                res[-1] = res[-1].rstrip() + " " + l.strip()
                continue
        if res and extrair_preco(n)[0] is None and re.match(r"^(\d{2,4}\s*(gb|tb)\b|1\s*tb\b|americano|japon|indiano|e-?sim|esim|pulseira|dubai|anatel|com chip|chip fisico|ll/?a|\d{1,2}\s*ram\b|[45]g$)", n):
            prev = norm(res[-1].strip())
            if extrair_preco(prev)[0] is None and re.search(r"iphone|watch|redmi|poco|xiaomi", prev):
                res[-1] = res[-1].rstrip() + " " + l.strip()
                continue
        res.append(l)
    fim = []
    for l in res:
        if re.search(r"(?i)xiaomi|redmi|poco", l):
            l = re.sub(r"(?i)(\d+)\s*gb\s*/\s*(\d+)\s*gb", r"\1/\2", l)
            l = re.sub(r"(?i)\b(\d{2,4})\s*gb\s+(\d{1,2})\s*ram\b", r"\2/\1", l)
        fim.append(l)
    return "\n".join(fim) + "\n"


def ler_seminovos(fornecedor, texto):
    """Lista de seminovos: blocos com modelo/armazenamento/grade, linha de bateria, avisos e linhas de cor com preço."""
    itens, ignoradas = [], []
    bloco = None
    ultimo = None
    dubai_sec = False  # seminovo de Dubai (🇦🇪) costuma ter peça trocada; dos EUA (🇺🇸) não
    eua_sec = False  # seção "Semi novo americano" (Bakkour): aparelho americano = eSIM
    linhas = [l for l in texto.splitlines() if l.strip()]
    pend = []  # BANANA/Bakkour: cores ANTES do preço ("⏸️LARANJA" / "⏸️AZUL" / "💵R$6.800")

    def cor_antes_do_preco(k):
        """Linha k só de cor: pertence ao PRÓXIMO preço se as linhas seguintes forem só cor até um preço sem cor."""
        for l2 in linhas[k + 1:]:
            t2 = norm(l2)
            p2, s2 = extrair_preco(t2)
            if p2 is not None:
                return not cores(s2) and not (detectar(s2, None) or (None,))[0]
            if not (cores(t2) and _so_cor(t2)):
                return False
        return False

    for k, bruta in enumerate(linhas):
        t = norm(bruta)
        # linha de grade/bateria ("🟰 GRADE A+ , 🔋85-99%", "🔋 85%-95%"): não é preço
        if bloco and ("🔋" in bruta or re.search(r"\d{2,3}\s*%", t)) and "$" not in t:
            g = re.search(r"grade\s*([abc]\+?)", t)
            if g and not bloco["grade"]:
                bloco["grade"] = g.group(1).upper()
            b = re.search(r"(\d{2,3})\s*%?\s*(-|a|ate)?\s*(\d{2,3})?\s*%", t)
            if b:
                bloco["bat"] = "100%" if b.group(1) == "100" else b.group(1) + "%+"
            continue
        e_dubai = "🇦🇪" in bruta or bool(re.search(r"\bdubai\b|emirad", t))
        e_eua = "🇺🇸" in bruta or bool(re.search(r"\bamerican[oa]s?\b|\busa\b|\bll/?a\b|\beua\b", t))
        preco, sem_preco = extrair_preco(t)
        mod = detectar(sem_preco, None)
        if not (mod and mod[0] == "iPhone"):
            if e_dubai:
                dubai_sec, eua_sec = True, False
            elif e_eua:
                dubai_sec = False
                eua_sec = bool(re.search(r"american", t)) or eua_sec
        if mod and mod[0] == "iPhone":
            g = re.search(r"grade\s*([abc]\+?)", t)
            dub = e_dubai or (dubai_sec and not e_eua)
            bloco = {"n": mod[1], "arm": armazenamento(sem_preco) or "", "grade": g.group(1).upper() if g else "", "bat": "",
                     "obs": "Dubai: consulte se há peça trocada" if dub else "", "hdr": t + (" esim" if eua_sec and not dub and not tipo_chip(t) else "")}
            ultimo = None
            pend = []
        elif bloco and e_dubai and not bloco["obs"]:
            bloco["obs"] = "Dubai: consulte se há peça trocada"
        if preco is None:
            if bloco and not (mod and mod[0] == "iPhone") and tipo_chip(t):
                bloco["hdr"] += " " + t  # "E-sim 🔋85% PARA CIMA🇺🇸" na linha abaixo do modelo
            b = re.search(r"bateria\D*(\d{2,3})\s*%", t)
            if b and bloco:
                bloco["bat"] = b.group(1) + ("%" if b.group(1) == "100" else "%+")
            elif bloco and ("⚠" in bruta or re.search(r"\bcom (detalhe|mensagem|marca|risco)|\bsem (face|true)|\btrocad", t)):
                txt = re.sub(r"[^\wÀ-ÿ ,.+%-]", "", bruta).strip()
                if re.search(r"mensagem", t):
                    txt = "Exibe aviso de peça não original no iOS"
                elif re.search(r"com detalhe", t):
                    txt = "Com detalhes de uso na carcaça ou tela"
                bloco["obs"] = txt[:1].upper() + txt[1:]
            elif bloco and cores(t) and _so_cor(t) and cor_antes_do_preco(k):
                pend += cores(t)
            elif ultimo is not None and cores(t) and _so_cor(t):
                ultimo["cores"] = sorted(set(ultimo["cores"]) | set(cores(t)))
            continue
        if not bloco:
            ignoradas.append(bruta.strip()); continue
        sim_s = ""
        for ctx in (sem_preco, bloco.get("hdr", "")):
            sim_s = tipo_chip(ctx)
            if sim_s:
                break
        # UM card por modelo + armazenamento + chip: grade e bateria vão na observação, não na variação
        partes = [bloco["arm"]] + ([sim_s] if sim_s else [])
        extra = ", ".join(x for x in ([f"Grade {bloco['grade']}"] if bloco["grade"] else []) + ([f"bateria {bloco['bat']}"] if bloco["bat"] else []))
        obs = " · ".join(x for x in (bloco["obs"], extra) if x)
        cs = sorted(set(cores(sem_preco)) | set(pend))
        pend = []
        ultimo = {"forn": fornecedor, "c": "Seminovos", "n": bloco["n"], "v": " · ".join(x for x in partes if x),
                  "obs": obs, "cores": cs, "custo": preco, "linha": bruta.strip()}
        itens.append(ultimo)
    return itens, ignoradas


def aplicar_margem(custo, cat, cfg, nome=""):
    cats = cfg.get("categorias", {})
    m = cats.get(chave_margem(cat, nome)) or cats.get(cat) or cfg.get("padrao", {"tipo": "%", "valor": 10})
    if m["tipo"] == "%":
        p = custo * (1 + m["valor"] / 100)
    elif m["tipo"] == "x":
        p = custo * m["valor"]
    else:
        p = custo + m["valor"]
    if cfg.get("arredondar_final_9", True):
        p = math.ceil((p + 1) / 10) * 10 - 1
    return int(round(p)), m


def arm_ordem(v):
    m = re.search(r"(\d+)\s*(GB|TB)", v or "")
    return (int(m.group(1)) * (1024 if m.group(2) == "TB" else 1)) if m else 0


def ref_item(c, n, v, obs=""):
    """Código curto e estável do card (mesmo modelo = mesmo código). Não revela fornecedor nem custo:
    o Isac encontra o fornecedor procurando o código no relatório da rodada."""
    import hashlib
    h = int(hashlib.sha1(f"{c}|{n}|{v}|{obs}".encode()).hexdigest(), 16)
    alf = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
    out = ""
    for _ in range(5):
        out += alf[h % 32]; h //= 32
    return out


def sim_padrao(it):
    """Todo iPhone sai com eSIM ou chip físico. Sem indicação na lista:
    lacrado do 14 em diante (e Air, Duo, Fold) = eSIM (aparelho americano); 13 ou anterior e seminovo = chip físico."""
    if not it["n"].startswith("iPhone") or re.search(r"eSIM|chip físico", it["v"]):
        return
    g = re.search(r"iPhone (\d{2})", it["n"])
    novo = not g or int(g.group(1)) >= 14
    sim = "eSIM" if (it["c"] == "iPhone" and novo) else "chip físico"
    partes = [x for x in it["v"].split(" · ") if x]
    partes.insert(1 if partes else 0, sim)
    it["v"] = " · ".join(partes)


TIER = [("Pro Max", 0), ("Pro", 1), ("Duo", 2), ("Fold", 2), ("Air", 3), ("Plus", 4), ("mini", 7)]


def ordem_iphone(nome):
    if nome.startswith("iPhone Duo") or nome.startswith("iPhone Fold"):
        ger = 18
    elif nome.startswith("iPhone Air"):
        ger = 17
    else:
        g = re.search(r"iPhone (\d{2})", nome)
        ger = int(g.group(1)) if g else 0
    tier = 5
    if re.search(r"iPhone \d{2}e\b", nome):
        tier = 6
    for k, v in TIER:
        if k in nome:
            tier = v
            break
    return (-ger, tier)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--listas", help="pasta com listas de lacrados (novos)")
    ap.add_argument("--seminovos", help="pasta com listas de seminovos")
    ap.add_argument("--margens", required=True)
    ap.add_argument("--base", required=True)
    ap.add_argument("--saida", required=True)
    ap.add_argument("--data")
    a = ap.parse_args()
    cfg = json.load(open(a.margens, encoding="utf-8"))
    base = json.load(open(a.base, encoding="utf-8"))
    out = Path(a.saida); out.mkdir(parents=True, exist_ok=True)

    todos, ign, usados = [], {}, {}
    arquivos = sorted(Path(a.listas).glob("*.txt")) if a.listas else []
    arq_semi = sorted(Path(a.seminovos).glob("*.txt")) if a.seminovos else []
    if not arquivos and not arq_semi:
        sys.exit("Nenhuma lista .txt encontrada")
    for f in arquivos:
        it, ig, us = ler_lista(f.stem, normalizar(f.read_text(encoding="utf-8", errors="ignore")))
        todos += it; ign[f.stem] = ig; usados[f.stem] = us
    for f in arq_semi:
        it, ig = ler_seminovos(f.stem, normalizar(f.read_text(encoding="utf-8", errors="ignore")))
        todos += it; ign[f.stem + " (seminovos)"] = ig

    grupos = defaultdict(list)
    for it in todos:
        if it["n"] == "MacBook Neo":
            it["n"] = 'MacBook Neo 13"'
        it["cores"] = sorted({cor_canonica(it["n"], c) for c in it.get("cores", [])})
        sim_padrao(it)
        grupos[(it["c"], it["n"], it["v"])].append(it)

    site, rel = [], []
    for (c, n, v), its in grupos.items():
        # UM card por modelo + variação (armazenamento, chip). Pedido do Isac: o card mostra o preço da COR MAIS CARA
        # (cada cor pelo fornecedor mais barato dela); as cores mais baratas vão em "outras" (consulte).
        por_cor, forn_cor = {}, {}
        for i in its:
            for cor in (i["cores"] or [""]):
                if cor not in por_cor or i["custo"] < por_cor[cor]:
                    por_cor[cor], forn_cor[cor] = i["custo"], {i["forn"]}
                elif i["custo"] == por_cor[cor]:
                    forn_cor[cor].add(i["forn"])
        coloridas = {k: v for k, v in por_cor.items() if k} or por_cor
        custo = max(coloridas.values())
        cores_min = sorted(k for k, v in coloridas.items() if v == custo and k)
        outras = sorted(k for k, v in coloridas.items() if v < custo and k)
        baratos = [i for i in its if i["custo"] == custo and (not cores_min or set(i["cores"]) & set(cores_min) or not i["cores"])] or [i for i in its if i["custo"] == custo]
        # observação (Dubai, grade, bateria, garantia) = a do fornecedor que define o preço do card
        obs = " / ".join(dict.fromkeys(i.get("obs", "") for i in baratos if i.get("obs")))
        preco, m = aplicar_margem(custo, c, cfg, n)
        ref = ref_item(c, n, v, obs.split(" · ")[0] if obs.startswith("Dubai") or obs.startswith("Lacrado") else "")
        item = {"c": c, "n": n, "v": v, "p": preco, "ref": ref}
        if cores_min:
            item["cores"] = cores_min
        if outras:
            item["outras"] = outras
        if obs:
            item["obs"] = obs
        site.append(item)
        por_forn = {}
        for i in sorted(its, key=lambda x: x["custo"]):
            por_forn.setdefault(i["forn"], i["custo"])
        rel.append({"ref": ref, "c": c, "n": n, "v": v + (f" · {obs}" if obs else ""), "custo": custo, "forn": ", ".join(sorted({i["forn"] for i in baratos})),
                    "margem": (f'{m["valor"]}%' if m["tipo"] == "%" else (f'x{m["valor"]}' if m["tipo"] == "x" else f'+R$ {m["valor"]}')), "preco": preco, "lucro": preco - custo,
                    "outros": "; ".join(f"{k2}: {v2}" for k2, v2 in por_forn.items()), "cores": ", ".join(cores_min),
                    "outras_cores": "; ".join(f"{k} {v2} ({', '.join(sorted(forn_cor[k]))})" for k, v2 in sorted(coloridas.items(), key=lambda x: x[1]) if k and v2 < custo)})

    # card sem variação (ex.: "MacBook Neo 13"" sem armazenamento) sai quando o mesmo modelo já tem cards com variação cobrindo as cores dele
    cores_var = defaultdict(set)
    for it in site:
        if it["v"]:
            cores_var[(it["c"], it["n"])] |= set(it.get("cores", []))
    avulsos = {id(it) for it in site if not it["v"] and it["c"] not in ("Carregadores", "Acessórios") and (it["c"], it["n"]) in cores_var and set(it.get("cores", [])) <= cores_var[(it["c"], it["n"])]}
    site = [it for it in site if id(it) not in avulsos]

    ordem_nome = defaultdict(int)
    for s in site:
        ordem_nome[s["n"]] = max(ordem_nome[s["n"]], s["p"])
    def chave(s):
        cat = CATS.index(s["c"]) if s["c"] in CATS else 99
        if s["n"].startswith("iPhone"):
            return (cat, ordem_iphone(s["n"]), 0, s["n"], arm_ordem(s["v"]), 0 if "eSIM" in s["v"] else 1, s.get("p", s.get("preco", 0)))
        return (cat, (0, 0), -ordem_nome[s["n"]], s["n"], arm_ordem(s["v"]), 0, s.get("p", s.get("preco", 0)))
    site.sort(key=chave); rel.sort(key=chave)

    hoje = a.data or datetime.now(timezone(timedelta(hours=-3))).strftime("%Y-%m-%d")
    # categorias sem lista nova nesta rodada ficam como estavam no site
    manter = [i for i in base.get("itens", []) if (not arquivos and i["c"] != "Seminovos") or (not arq_semi and i["c"] == "Seminovos")]
    if base.get("exemplo"):
        manter = []
    site = sorted(site + manter, key=chave)
    for it in site:
        it.setdefault("ref", ref_item(it["c"], it["n"], it["v"], it.get("obs", "")))
    base["itens"] = site
    if arquivos:
        base["atualizado"] = hoje
    if arq_semi:
        base["atualizado_seminovos"] = hoje
    base["exemplo"] = bool(cfg.get("margens_de_exemplo", False))
    json.dump(base, open(out / "prices.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    with open(out / "relatorio.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["Ref", "Categoria", "Modelo", "Variação", "Cores", "Fornecedor mais barato", "Custo", "Margem", "Preço site", "Lucro", "Todos os fornecedores", "Cores mais baratas (consulte)"])
        for r in rel:
            w.writerow([r.get("ref", ""), r["c"], r["n"], r["v"], r["cores"], r["forn"], r["custo"], r["margem"], r["preco"], r["lucro"], r["outros"], r["outras_cores"]])

    resumo = {"data": hoje, "fornecedores": [f.stem for f in arquivos + arq_semi], "linhas_lidas": len(todos), "modelos_no_site": len(site),
              "nao_reconhecidas": ign, "seminovos_ignorados": usados, "relatorio": rel}
    json.dump(resumo, open(out / "resumo.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{len(arquivos) + len(arq_semi)} fornecedores | {len(todos)} linhas reconhecidas | {len(site)} modelos no site")
    for k, v in ign.items():
        if v:
            print(f"\n[{k}] linhas não reconhecidas ({len(v)}):"); [print("  -", x) for x in v]
    for k, v in usados.items():
        if v:
            print(f"\n[{k}] seminovos/vitrine ignorados: {len(v)}")


if __name__ == "__main__":
    main()
