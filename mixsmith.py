# -*- coding: utf-8 -*-
"""
Mixsmith – Start, Kommandozeile und Trennungs-Worker.

  python mixsmith.py                                                   -> grafische Oberfläche
  python mixsmith.py --learn-mix ref1.wav ref2.wav --name "Mein Mix"  -> Mix-Profil aus Referenzsongs
  python mixsmith.py --mix-profile "Mein Mix" --tracks --name "Song" --out "C:\\Ausgabe" kick.wav snare.wav bass.wav vox.wav
  python mixsmith.py --tracks --groups instrumental,no_guitar --out "C:\\Ausgabe" bass.wav gitarre.wav vox.wav      (Mix ohne Referenz, dazu zwei Gruppen)
  python mixsmith.py --mix-profile "Mein Mix" --out "C:\\Ausgabe" rohmix1.wav rohmix2.wav    (Rohmix: KI-Trennung, dann Mix)
  python mixsmith.py --profile "Laut und hell" --out "C:\\Ausgabe" song1.wav song2.wav     (nur Mastering)
  python mixsmith.py --learn "C:\\Referenzen" --name "Mein Profil"
  python mixsmith.py --extract-stems --model auto --out "C:\\Stems" song.wav
  python mixsmith.py --extract-stems --groups guitar,no_guitar --out "C:\\Stems" song.wav      (nur die Gitarre und der Song ohne Gitarre)
  python mixsmith.py --install-ai      (lädt die KI-Trennung nach; --remove-ai entfernt sie wieder)
  Mixsmith --update                    (installiert die neueste Version und startet sie; nur mit den fertigen Paketen)

Mix-Optionen: --balance --tone --dynamics --transients --stereo --fx (je 0..1) --peak-db -3 --master [--master-profile NAME] [--preset stream|…]
Mastering-Optionen: --preset stream|apple|loud|club|cd --peak sample|true --ceiling -0.1 --lufs -11.4 --strength 1.0 --max-eq 9
  --presence-full 4 --presence-cap 7 --deharsh 0.5 --warm 0 --air 0 --bass-mono 150 --width profil|aus|<dB> --release 120
  (gelten mit --master auch für das Mastern eines Mixes)
  --glue 0.0 --clip 1.0 --vocals 0 --drums 0 --bass 0 --other 0 --bits 24|16 --no-declip
Vorhandene Dateien im Ausgabeordner bleiben erhalten, neue bekommen eine Nummer. --overwrite ersetzt sie.
"""
import os, re, sys, argparse

APP = "Mixsmith"

def _ensure_streams():
    """Windowed builds have no console: route stdout/stderr into a log file so libraries that print do not crash."""
    if sys.stdout is None or sys.stderr is None:
        if sys.platform == "win32": base = os.environ.get("APPDATA", os.path.expanduser("~"))
        elif sys.platform == "darwin": base = os.path.join(os.path.expanduser("~"), "Library", "Application Support")
        else: base = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
        d = os.path.join(base, APP)
        try:
            os.makedirs(d, exist_ok=True); f = open(os.path.join(d, "log.txt"), "a", encoding="utf-8", errors="replace")
        except Exception:
            f = open(os.devnull, "w")
        if sys.stdout is None: sys.stdout = f
        if sys.stderr is None: sys.stderr = f
    for s in (sys.stdout, sys.stderr):      # Windows-Konsole (cp1252) soll an Sonderzeichen nicht scheitern
        try: s.reconfigure(errors="replace")
        except Exception: pass

GUI_FLAGS = ("--no-splash", "--ai-setup")          # --ai-setup: the installer asks the window to download the AI part right away

def number(lo, hi):
    """Type of an option: a number within these limits (also rejects nan)."""
    def read(s):
        try: v = float(s.replace(",", "."))
        except ValueError: v = float("nan")
        if not lo <= v <= hi: raise argparse.ArgumentTypeError("„%s“ ist nicht möglich, erlaubt sind Zahlen von %g bis %g" % (s, lo, hi))
        return v
    return read

def width_arg(s):
    return s if s in ("profil", "aus") else number(-12, 12)(s)

def _cli(argv):
    import audio_core as mc
    ap = argparse.ArgumentParser(prog="mixsmith", description="Mixsmith – Mixing und Mastering nach Referenz")
    ap.add_argument("files", nargs="*"); ap.add_argument("--profile"); ap.add_argument("--out"); ap.add_argument("--learn"); ap.add_argument("--name")
    ap.add_argument("--preset", choices=[k for k in mc.PRESETS if k != "profil"])
    ap.add_argument("--peak", choices=["sample", "true"]); ap.add_argument("--ceiling", type=number(-12, 0)); ap.add_argument("--lufs", type=number(-60, -5))
    ap.add_argument("--strength", type=number(0, 1), default=1.0); ap.add_argument("--max-eq", type=number(0, 24), default=9.0)
    ap.add_argument("--presence-full", type=number(0, 24), default=4.0); ap.add_argument("--presence-cap", type=number(0, 24), default=7.0); ap.add_argument("--deharsh", type=number(0, 1), default=0.5)
    ap.add_argument("--warm", type=number(-12, 12), default=0.0); ap.add_argument("--air", type=number(-12, 12), default=0.0); ap.add_argument("--bass-mono", type=number(0, 500), default=150.0)
    ap.add_argument("--width", type=width_arg, default="profil", help="profil | aus | Zahl in dB (manuell)"); ap.add_argument("--release", type=number(10, 1000), default=120.0)
    ap.add_argument("--glue", type=number(0, 1), default=0.0, help="Bus-Kompression 0..1"); ap.add_argument("--clip", type=number(0, 12), default=1.0, help="Soft-Clipper in dB (0 = aus)")
    for s in ("vocals", "drums", "bass", "other"): ap.add_argument("--" + s, type=number(-24, 24), default=0.0, help="Stem-Balance in dB")
    ap.add_argument("--bits", type=int, default=24, choices=[16, 24]); ap.add_argument("--no-declip", action="store_true")
    ap.add_argument("--model", default="auto", choices=["auto"]+[k for k, v in mc.SEP_MODELS.items() if not v.get("internal")], help="Trennmodell")
    ap.add_argument("--extract-stems", action="store_true", help="Dateien in Einzelspuren zerlegen")
    ap.add_argument("--learn-track", nargs="+", metavar="REF", help="Instrument-Profil aus Referenzdateien lernen"); ap.add_argument("--instrument", default="Gitarre", choices=mc.INSTRUMENTS)
    ap.add_argument("--separate", action="store_true", help="Referenzen sind komplette Songs (Stem-Trennung nötig)"); ap.add_argument("--track-profile", help="Spuren an dieses Instrument-Profil angleichen")
    ap.add_argument("--saturation", type=number(0, 1), default=0.0); ap.add_argument("--stems-dir", help="Stems der Referenzsongs hier speichern")
    ap.add_argument("--fx", type=number(0, 1.5), default=None, help="Stärke der übernommenen Effekte 0..1 (Spur-Angleich Standard 1, Mix Standard 0)")
    # mixing
    ap.add_argument("--learn-mix", nargs="+", metavar="REF", help="Mix-Profil aus Referenzsongs lernen"); ap.add_argument("--no-fx-analysis", action="store_true", help="beim Lernen keine Effekte messen (geht schneller)")
    ap.add_argument("--mix-profile", help="Mix-Profil, nach dem gemischt wird ('-' = ohne Referenz, auch ohne diese Angabe)"); ap.add_argument("--tracks", action="store_true", help="Dateien sind Einzelspuren eines Songs (sonst Rohmixe)")
    ap.add_argument("--balance", type=number(0, 1), default=1.0); ap.add_argument("--tone", type=number(0, 1), default=0.7); ap.add_argument("--dynamics", type=number(0, 1), default=0.6)
    ap.add_argument("--transients", type=number(0, 1), default=0.5); ap.add_argument("--stereo", type=number(0, 1), default=0.7); ap.add_argument("--peak-db", type=number(-24, 0), default=-3.0)
    ap.add_argument("--master", action="store_true", help="nach dem Mix mastern"); ap.add_argument("--master-profile", help="Mastering-Profil (Standard: aus dem Mix-Profil)")
    ap.add_argument("--save-tracks", action="store_true", help="bearbeitete Einzelspuren mitspeichern")
    ap.add_argument("--groups", help="Spurgruppen exportieren, kommagetrennt. Nur eine Rolle: vocals, lead, backing, drums, bass, guitar, piano, other; "
                                     "alles ohne sie: instrumental (= ohne Gesang), no_lead, no_backing, no_drums, no_bass, no_guitar, no_piano, no_other; "
                                     "roles = je Rolle eine Datei. Mit --extract-stems: nur diese Dateien statt aller Spuren")
    ap.add_argument("--overwrite", action="store_true", help="vorhandene Ausgabedateien und Profile gleichen Namens ersetzen (sonst werden neue nummeriert)")
    ap.add_argument("--install-ai", action="store_true", help="KI-Trennung herunterladen und einrichten (je nach Rechner 0,3 bis 4 GB)"); ap.add_argument("--remove-ai", action="store_true", help="heruntergeladene KI-Trennung wieder entfernen")
    ap.add_argument("--version", action="version", version="Mixsmith "+mc.APP_VERSION)
    ap.add_argument("--update", action="store_true", help="nach einer neuen Version suchen, sie installieren und starten")
    ap.add_argument("--no-splash", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args([re.sub(r"^-(\d+),(\d+)$", r"-\1.\2", s) for s in argv])            # "-11,4" would count as an unknown option
    width = lambda: (a.width, 0.0) if a.width in ("profil", "aus") else ("manuell", a.width)
    errors = []; taken = mc.OutputNames(a.overwrite)
    def new_name(name, names):
        """Name of a profile to learn: an existing one is only replaced with --overwrite."""
        name = mc.safe_name(name); have = {n.casefold() for n in names}; cand = name; i = 2
        while cand.casefold() in have and not a.overwrite: cand = "%s (%d)" % (name, i); i += 1
        if cand != name: print("„%s“ gibt es schon, das neue Profil heißt „%s“. Mit --overwrite wird das alte ersetzt." % (name, cand))
        return cand
    def mastering():
        """Options of the mastering chain, for finished songs and for --master after a mix."""
        pr = mc.PRESETS[a.preset or "profil"]; wm, wv = width()
        return dict(peak_mode=a.peak or pr["peak_mode"], ceiling_db=a.ceiling if a.ceiling is not None else pr["ceiling"], target_lufs=a.lufs if a.lufs is not None else pr["lufs"],
                    strength=a.strength, max_eq=a.max_eq, presence_full=a.presence_full, presence_cap=a.presence_cap, deharsh_scale=a.deharsh, low_shelf_db=a.warm, high_shelf_db=a.air,
                    bass_mono_hz=a.bass_mono, width_mode=wm, width_db_manual=wv, release_ms=a.release, glue=a.glue, clip_db=a.clip, do_declip=not a.no_declip)
    def failed(f, e): errors.append(f); print("FEHLER %s: %s" % (os.path.basename(f), e))         # the other files are still processed
    def group_keys(possible):
        keys = [k.strip() for k in (a.groups or "").split(",") if k.strip()]; bad = [k for k in keys if k not in possible]
        if bad: raise RuntimeError("Unbekannte Gruppe(n): %s – möglich sind %s" % (", ".join(bad), ", ".join(possible)))
        return keys
    if a.update:
        import update, ai_setup
        d = update.check()
        if d is None: print("Mixsmith %s ist auf dem neuesten Stand." % mc.APP_VERSION); return
        print("Neu: Version %s (%s)" % (d["version"], ai_setup.gb(d["groesse"])))
        if update.target() is None: raise RuntimeError("Diese Fassung kann sich nicht selbst ersetzen. Die neue Version gibt es hier: "+update.PAGE)
        if not update.install(update.fetch(d, log=lambda t: None)): raise RuntimeError("Das Update wurde nicht installiert.")
        print("Die neue Version wird eingespielt und startet dann.", flush=True); update.restart(); return
    if a.remove_ai:
        import ai_setup
        ai_setup.remove(); print("Die heruntergeladene KI-Trennung ist entfernt.")
        if not a.install_ai: return
    if a.install_ai:
        import ai_setup
        if mc.separation_available(): print("Die KI-Trennung ist schon da."); return
        pl = ai_setup.plan(); print("KI-Trennung: %s\nDownload %s nach %s" % (pl["text"], ai_setup.gb(pl["download"]), mc.AI_DIR)); last = [-1]
        def say(t, frac=[0.0]):
            if t.startswith("Lade"):
                k = int(frac[0]*20)
                if k == last[0]: return
                last[0] = k
            print("  "+t, flush=True)
        ai_setup.install(log=say, progress=lambda f: say.__defaults__[0].__setitem__(0, f)); return
    if a.extract_stems:
        if not a.files: raise RuntimeError("Keine Dateien angegeben.")
        import mix_core as mx
        want = None; without = []
        if a.groups:
            keys = group_keys([k for k in mx.GROUP_PRESETS if k == "roles" or mx.GROUP_KEYS[k][0] not in mx.VOCAL_PARTS])       # the separation knows only "vocals"
            want = None if "roles" in keys else [k for k in keys if not mx.GROUP_KEYS[k][1]]
            without = [mx.GROUP_KEYS[k][0] for k in keys if k != "roles" and mx.GROUP_KEYS[k][1]]
        for f in a.files:
            try: mc.extract_stems(f, a.out or os.path.join(os.getcwd(), "Stems"), model=a.model, bits=a.bits, want=want, without=without, taken=taken, protect=a.files)
            except Exception as e: failed(f, e)
    elif a.learn_mix:
        import mix_core as mx
        mx.learn_mix_profile(a.learn_mix, new_name(a.name or "Mix-Profil", mx.list_mix_profiles()), model=a.model, analyse_fx=not a.no_fx_analysis, stems_dir=a.stems_dir)
    elif a.mix_profile or ((a.tracks or a.groups or a.save_tracks or a.master) and not (a.learn_track or a.track_profile or a.learn)):      # these options only exist for mixing
        import mix_core as mx
        if not a.files: raise RuntimeError("Keine Dateien angegeben.")
        prof = None if a.mix_profile in (None, "-") else mx.load_mix_profile(a.mix_profile)
        master = None
        if a.master:
            master = mc.load_profile(a.master_profile or a.profile) if a.master_profile or a.profile else (mx.master_profile_from_mix(prof) if prof else mc.load_profile(mc.list_profiles()[0]))
        mkw = mastering(); out = a.out or os.path.join(os.getcwd(), "Mix-Ausgabe")
        kw = dict(balance=a.balance, tone=a.tone, dynamics=a.dynamics, transients=a.transients, width=a.stereo, fx=a.fx or 0.0, peak_db=a.peak_db)
        rows = []
        groups = dict(presets=group_keys(mx.GROUP_PRESETS)) if a.groups else None
        if a.tracks:
            tracks, sr = mx.load_tracks(a.files)
            for t in tracks:
                t["part"] = mx.guess_track_role(t["name"]); t["role"] = mx.base_role(t["part"]); print("  %s → %s" % (t["name"], mx.ROLE_DE[t["part"]]))
            name = a.name or mx.song_name_for(a.files[0])
            chans = [dict(mx.CHANNEL_DEFAULTS) for _ in tracks]
            res, o = mx.process_mix(tracks, sr, name, out, prof, chans, master=master, master_kw=mkw, bits=a.bits, save_parts=a.save_tracks, groups=groups, taken=taken, protect=a.files, **kw)
            rows = mx.protocol_rows(o["name"], res, prof, tracks, chans)
        else:
            for f in a.files:
                try:
                    print(os.path.basename(f)); tracks, sr, _ = mx.song_parts(f, model=a.model); chans = [dict(mx.CHANNEL_DEFAULTS) for _ in tracks]
                    song = os.path.splitext(os.path.basename(f))[0]
                    res, o = mx.process_mix(tracks, sr, song, out, prof, chans, master=master, master_kw=mkw, bits=a.bits,
                                             save_parts=a.save_tracks, groups=groups, taken=taken, protect=a.files, **kw)
                    rows += mx.protocol_rows(o["name"], res, prof, tracks, chans); del tracks, res          # the audio of a long list would fill the memory
                except Exception as e: failed(f, e)
        if rows: mx.write_mix_protocol(rows, out, taken)
    elif a.learn_track:
        mc.learn_instrument_profile(a.learn_track, new_name(a.name or "Instrument-Profil", mc.list_instrument_profiles()), a.instrument, separate=a.separate, stems_dir=a.stems_dir, model=a.model, analyse_fx=not a.no_fx_analysis)
    elif a.track_profile:
        prof = mc.load_instrument_profile(a.track_profile); wm, wv = width(); fxs = 1.0 if a.fx is None else a.fx
        if not a.files: raise RuntimeError("Keine Dateien angegeben.")
        fx = {k: dict(v, strength=fxs) for k, v in prof["effects"].items() if mc.fx_reliable(v)}; unsure = [k for k in prof["effects"] if k not in fx]
        if unsure: print("Nicht angewendet, weil unsicher erkannt: %s" % "; ".join(mc.describe_effect(k, prof["effects"][k]) for k in unsure))
        rows = mc.run_track_batch(a.files, prof, a.out or os.path.join(os.getcwd(), "Spur-Ausgabe"), strength=a.strength, max_eq=a.max_eq, saturation=a.saturation,
                                  width_mode=wm, width_db_manual=wv, target_lufs=a.lufs, out_bits=a.bits, fx=fx, taken=taken); errors = a.files[len(rows):]
    elif a.learn:
        mc.learn_profile(a.learn, new_name(a.name or os.path.basename(a.learn.rstrip("/\\")), mc.list_profiles()))
    elif a.files:
        prof = mc.load_profile(a.profile or (mc.list_profiles() or [None])[0])
        rows = mc.run_batch(a.files, prof, a.out or os.path.join(os.getcwd(), "Master-Ausgabe"), stem_gains=dict(vocals=a.vocals, drums=a.drums, bass=a.bass, other=a.other),
                            stem_model=a.model, out_bits=a.bits, taken=taken, **mastering()); errors = a.files[len(rows):]
    else: raise RuntimeError("Keine Dateien angegeben. Alle Optionen zeigt --help, ohne Optionen öffnet sich das Fenster.")
    if errors: print("%d von %d Datei(en) nicht verarbeitet." % (len(errors), len(a.files))); sys.exit(1)

def main():
    _ensure_streams()
    if len(sys.argv) >= 3 and sys.argv[1] == "--sep-worker":
        import audio_core as mc
        mc._sep_worker(sys.argv[2]); sys.exit(0)
    # GUI-only flags and the process serial number older macOS versions pass to app bundles are not CLI jobs
    args = [a for a in sys.argv[1:] if a not in GUI_FLAGS and not a.startswith("-psn_")]
    if args:
        try: _cli(args); return
        except SystemExit:
            raise
        except Exception as e:
            print("FEHLER: %s" % e if isinstance(e, RuntimeError) else "FEHLER: %s: %s" % (type(e).__name__, e)); sys.exit(1)
    import mixsmith_gui
    mixsmith_gui.run()

if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    main()
