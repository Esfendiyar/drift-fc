"""DRIFT FC: Nex League'deki herkese acik sayfalardan fikstur, sonuc, puan durumu
ve kadro istatistiklerini okuyup veri.js dosyasina yazar. Ek kurulum gerekmez."""
import datetime, html, json, os, re, sys, time, urllib.request

KOD = "DFT"
SITE = "https://nexleagues.com"
LIG = SITE + "/leagues/nex-super-lig"
KLASOR = os.path.dirname(os.path.abspath(__file__))


def indir(url):
    istek = urllib.request.Request(url, headers={"User-Agent": "DRIFT-FC-site/1.0 (+nexleagues.com/teams/DFT)"})
    for deneme in range(3):
        try:
            with urllib.request.urlopen(istek, timeout=30) as c:
                return c.read()
        except Exception:
            if deneme == 2:
                raise
            time.sleep(5)


def metin(p):
    p = re.sub(r"<!--.*?-->|<svg.*?</svg>", "", p, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", p))).strip()


def satirlar(sayfa):
    return [re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S) for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", sayfa, re.S)]


def logo(p):
    m = re.search(r'src="(' + re.escape(SITE) + r'/media/team_logo/[0-9a-f]{2}/([0-9a-f-]{36})\.webp)"', p)
    if not m:
        return ""
    yol = os.path.join(KLASOR, "logolar", m[2] + ".webp")
    if not os.path.exists(yol):
        try:
            veri = indir(m[1])
            os.makedirs(os.path.dirname(yol), exist_ok=True)
            with open(yol, "wb") as f:
                f.write(veri)
        except Exception as e:
            print("logo indirilemedi:", m[1], e)
            return ""
    return "logolar/" + m[2] + ".webp"


def sayi(t):
    m = re.search(r"-?\d+", t)
    return int(m[0]) if m else None


def puan_durumu(sayfa):
    out = []
    for h in satirlar(sayfa):
        kod = re.search(r'href="/teams/([^"/?]+)"', "".join(h))
        if not kod or len(h) < 10:
            continue
        ad = metin(re.search(r'<a [^>]*href="/teams/[^"]+"[^>]*>(.*?)</a>', "".join(h), re.S)[1])
        o, g, b, m, ag, yg, av, p = [sayi(metin(x)) for x in h[-8:]]
        if None in (o, g, b, m, p) or g * 3 + b < p or g + b + m != o:
            raise ValueError("puan durumu satiri beklenen bicimde degil: " + ad)
        out.append(dict(s=len(out) + 1, kod=kod[1], team=ad, logo=logo("".join(h)), o=o, g=g, b=b, m=m, ag=ag, yg=yg, av=av, p=p))
    return out


def fikstur(sayfa, biz):
    out = []
    for h in satirlar(sayfa):
        if len(h) < 7:
            continue
        zaman = re.search(r'dateTime="([^"]+)"', h[0], re.I)
        kimlik = re.search(r"/matches/([0-9a-f-]{36})", h[6])
        if not kimlik:
            continue
        ev, dep, durum = metin(h[2]), metin(h[4]), metin(h[5])
        evde = ev == biz
        if not evde and dep != biz:
            continue
        kutu = [sayi(metin(x)) for x in re.findall(r'<span class="nxt-score-box">(.*?)</span>', h[3], re.S)]
        bitti = len(kutu) == 2 and None not in kutu and not re.search(r"yaklaşan|canlı|devam|iptal|ertelen", durum.lower())
        hafta = re.search(r"(\d+)\. Hafta", metin(h[1]))
        out.append(dict(id=kimlik[1], when=zaman[1] if zaman else "", home=evde, opp=dep if evde else ev,
                        logo=logo(h[4] if evde else h[2]), comp="Nex Süper Lig" + (" • " + hafta[0] if hafta else ""),
                        durum=durum, bitti=bitti, gf=(kutu[0] if evde else kutu[1]) if bitti else None,
                        ga=(kutu[1] if evde else kutu[0]) if bitti else None, forfeit="hükmen" in durum.lower()))
    return out


def hafta_oku(sayfa, hafta):
    """Bir haftanin maclari: [hafta, ev kodu, deplasman kodu, ev golu, dep golu]; oynanmadiysa goller None."""
    out, adlar = [], {}
    for k in re.findall(r'<a href="/leagues/[^"]+/matches/[0-9a-f-]{36}" class="nexl-match .*?</a>', sayfa, re.S):
        kod = re.findall(r'<span class="nexl-crest[^"]*" title="([^"]*)"><span aria-hidden="true">([^<]*)</span>', k)
        if len(kod) != 2 or metin(re.search(r'nexl-week-chip">(.*?)</span>', k, re.S)[1]) != f"{hafta}. Hafta":
            continue
        for ad, c in kod:
            adlar[html.unescape(c)] = html.unescape(ad)
        skor = re.search(r'nexl-score is-final" aria-label="Skor (\d+) - (\d+)"', k)
        out.append([hafta, html.unescape(kod[0][1]), html.unescape(kod[1][1])] + ([int(skor[1]), int(skor[2])] if skor else [None, None]))
    return out, adlar


def lig_maclari(eski):
    """Sadece biten mac sayisi degisen haftalari yeniden okur."""
    ana = indir(LIG + "?section=fixtures").decode("utf-8")
    sayilar = {int(h): int(b) for h, b in re.findall(
        r'week=(\d+)"(?:(?!</a>).)*?option-meta">(\d+)', re.sub(r"<!--.*?-->|<svg.*?</svg>", "", ana, flags=re.S), re.S)}
    maclar, adlar = list(eski.get("lig", [])), dict(eski.get("adlar", {}))
    for h, biten in sorted(sayilar.items()):
        var = [m for m in maclar if m[0] == h]
        if var and sum(m[3] is not None for m in var) == biten:
            continue
        yeni, ad = hafta_oku(indir(f"{LIG}?section=fixtures&week={h}").decode("utf-8"), h)
        if yeni:
            maclar = [m for m in maclar if m[0] != h] + yeni
            adlar.update(ad)
        time.sleep(0.5)
    return sorted(maclar, key=lambda m: m[0]), adlar


def yerine_gecenler(maclar, tablo):
    """Ligden ayrilan takimin yerine kim girdi? Ikinci yari ilk yarinin aynisi oldugu icin rakiplerden bulunur."""
    simdi, yari = {t["kod"] for t in tablo}, len(tablo) - 1
    rakip = {}
    for h, a, b, *_ in maclar:
        rakip[(h, a)], rakip[(h, b)] = b, a
    yer = {}
    for (h, x), y in rakip.items():
        if h <= yari and x not in simdi and y in simdi:
            z = rakip.get((h + yari, y))
            if z in simdi:
                yer[x] = z
    return yer


def sira_gecmisi(maclar, yer, tablo):
    out, puan = [], {t["kod"]: [0, 0, 0] for t in tablo}
    for h in sorted({m[0] for m in maclar}):
        bizim = False
        for _, a, b, x, y in (m for m in maclar if m[0] == h):
            a, b = yer.get(a, a), yer.get(b, b)
            if x is None or a not in puan or b not in puan:
                continue
            bizim = bizim or KOD in (a, b)
            for t, f, g in ((a, x, y), (b, y, x)):
                puan[t][0] += 3 if f > g else 1 if f == g else 0
                puan[t][1] += f - g
                puan[t][2] += f
        if bizim:
            out.append([h, sorted(puan, key=lambda t: puan[t], reverse=True).index(KOD) + 1, puan[KOD][0]])
    return out


def takvim(maclar, damga):
    def k(t):
        return t.replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;")
    def katla(satir):
        b, parca = satir.encode("utf-8"), []
        while len(b) > 73:
            n = 73
            while b[n] & 0xC0 == 0x80:
                n -= 1
            parca.append(b[:n].decode("utf-8"))
            b = b" " + b[n:]
        return "\r\n".join(parca + [b.decode("utf-8")])
    s = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//DRIFT FC//TR", "X-WR-CALNAME:DRIFT FC Maçları", "X-WR-TIMEZONE:Europe/Istanbul",
         "REFRESH-INTERVAL;VALUE=DURATION:PT6H", "X-PUBLISHED-TTL:PT6H"]
    for m in maclar:
        if not m["when"] or "iptal" in m["durum"].lower():
            continue
        t = datetime.datetime.fromisoformat(m["when"].replace("Z", "+00:00"))
        ad = f"DRIFT FC - {m['opp']}" if m["home"] else f"{m['opp']} - DRIFT FC"
        if m["bitti"]:
            ad += f" ({m['gf']}-{m['ga']})" if m["home"] else f" ({m['ga']}-{m['gf']})"
        s += ["BEGIN:VEVENT", f"UID:{m['id']}@driftfc", "DTSTAMP:" + re.sub(r"[-:]", "", damga), t.strftime("DTSTART:%Y%m%dT%H%M%SZ"),
              (t + datetime.timedelta(minutes=30)).strftime("DTEND:%Y%m%dT%H%M%SZ"), "SUMMARY:" + k(ad), "DESCRIPTION:" + k(m["comp"]),
              "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:DRIFT FC maçı", "TRIGGER:-PT30M", "END:VALARM", "END:VEVENT"]
    return "\r\n".join(katla(x) for x in s + ["END:VCALENDAR"]) + "\r\n"


def kadro(sayfa):
    out = []
    for h in satirlar(sayfa):
        ad = re.search(r'<a [^>]*href="/players/[^"]+"[^>]*>(.*?)</a>', "".join(h), re.S)
        if ad and len(h) >= 9:
            # sutunlar: #, Oyuncu, Mevki, Rol, Platform, Mac, Gol, Asist...
            out.append(dict(name=metin(ad[1]), rol=metin(h[3]), mac=sayi(metin(h[5])), gol=sayi(metin(h[6])), asist=sayi(metin(h[7]))))
    return out


def mac_detay(kimlik, evde):
    """Mac sayfasindan takim istatistikleri ve oyuncu reytinglerini okur. [biz, rakip] sirasiyla."""
    sayfa = indir(f"{SITE}/leagues/nex-super-lig/matches/{kimlik}").decode("utf-8")
    sat = [[metin(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)] for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", sayfa, re.S)]
    ist, tablolar, simdiki = {}, [], None
    anahtar = {"Şut": "sut", "Pas": "pas", "Pas Başarı %": "pasb", "Müdahale": "mud", "Kırmızı Kart": "kart"}
    for h in sat:
        if len(h) == 3 and h[1] in anahtar:
            a, b = sayi(h[0].replace("%", "")), sayi(h[2].replace("%", ""))
            ist[anahtar[h[1]]] = [a, b] if evde else [b, a]
        elif h and h[0].startswith("# Avatar"):
            simdiki = []
            tablolar.append(simdiki)
        elif simdiki is not None and len(h) >= 8:
            ad = h[1].split(" ")[0]
            kurt = re.search(r"(\d+) kurtarış", h[1])
            try:
                simdiki.append(dict(ad=ad, mevki=h[2], gol=int(h[3]), asist=int(h[4]), pas=int(h[5]), mud=int(h[6]),
                                    rating=float(h[7]), kurtaris=int(kurt[1]) if kurt else None))
            except ValueError:
                pass
    if len(tablolar) != 2 or not ist:
        raise ValueError("mac sayfasi okunamadi")
    dizilis = re.findall(r"Saha Dizilişi.*?(\d(?:-\d)+)", metin(sayfa))
    oy = tablolar if evde else tablolar[::-1]
    return dict(ist=ist, biz=oy[0], rakip=oy[1], dizilis=[x for x in dizilis][:2] if evde else [x for x in dizilis][:2][::-1])


def main():
    takim = SITE + "/teams/" + KOD
    tablo = puan_durumu(indir(LIG).decode("utf-8"))
    biz = next((t["team"] for t in tablo if t["kod"] == KOD), None)
    if not biz:
        sys.exit("DRIFT puan durumunda bulunamadi. Eski veri korunuyor.")
    maclar = fikstur(indir(takim + "?view=fikstur").decode("utf-8"), biz)
    if not maclar:
        sys.exit("Fikstur okunamadi (sayfa degismis olabilir). Eski veri korunuyor.")
    kodlar = {t["team"]: t["kod"] for t in tablo}
    yol0 = os.path.join(KLASOR, "veri.js")
    try:
        with open(yol0, encoding="utf-8") as f:
            onceki = {m["id"]: m for m in json.loads(re.search(r"\{.*\}", f.read(), re.S)[0]).get("matches", [])}
    except Exception:
        onceki = {}
    simdi = datetime.datetime.now(datetime.timezone.utc)
    for m in maclar:
        if not m["bitti"]:
            continue
        eskid = onceki.get(m["id"], {}).get("detay")
        try:
            taze = (simdi - datetime.datetime.fromisoformat(m["when"].replace("Z", "+00:00"))).total_seconds() < 3 * 3600
        except Exception:
            taze = False
        if eskid and not taze:
            m["detay"] = eskid
            continue
        try:
            m["detay"] = mac_detay(m["id"], m["home"])
        except Exception as e:
            print("mac detayi okunamadi:", m["id"], e)
            if eskid:
                m["detay"] = eskid
    for m in maclar:
        m["kod"] = kodlar.get(m["opp"], "")
    yol = os.path.join(KLASOR, "veri.js")
    try:
        with open(yol, encoding="utf-8") as f:
            eski = json.loads(re.search(r"\{.*\}", f.read(), re.S)[0])
    except Exception:
        eski = {}
    yeni = dict(table=tablo, matches=maclar, players=kadro(indir(takim + "?view=kadro").decode("utf-8")))
    try:
        lig, adlar = lig_maclari(eski)
        yer = yerine_gecenler(lig, tablo)
        yeni.update(lig=lig, adlar=adlar, yer=yer, gecmis=sira_gecmisi(lig, yer, tablo))
    except Exception as e:  # rakip analizi eksik kalsa da fikstur ve skorlar guncellensin
        print("lig maclari okunamadi:", e)
        yeni.update({k: eski[k] for k in ("lig", "adlar", "yer", "gecmis") if k in eski})
    if {k: v for k, v in eski.items() if k != "at"} == yeni:
        print("Degisiklik yok.")
        return
    yeni["at"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with open(yol, "w", encoding="utf-8") as f:
        f.write("window.NEX = " + json.dumps(yeni, ensure_ascii=False) + ";\n")
    with open(os.path.join(KLASOR, "takvim.ics"), "w", encoding="utf-8", newline="") as f:
        f.write(takvim(maclar, yeni["at"]))
    print(f"Guncellendi: {len(tablo)} takim, {len(maclar)} mac, {len(yeni['players'])} oyuncu.")


if __name__ == "__main__":
    main()
