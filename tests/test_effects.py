# Effect analysis: known effects on a played part are found with the right settings, a dry part and a repeated bar give none.
from common import *
from scipy import signal
settings({})
def part(seed, sec=36, loop=False):
    """Plucked strings (Karplus-Strong), played freely or as the same bar again and again."""
    r = np.random.default_rng(seed); n = int(sec*SR); y = np.zeros(n+2*SR); bar = None; t = 0.05
    def phrase(length):
        z = np.zeros(int(length*SR)+2*SR); s = 0.0
        while s < length-0.1:
            N = int(SR/r.choice([110, 131, 147, 165, 196, 220, 262, 294, 330])); L = int(r.choice([0.3, 0.45, 0.6])*SR); e = np.zeros(L); e[:N] = r.uniform(-1, 1, N)
            a = np.zeros(N+2); a[0] = 1; a[N] = a[N+1] = -0.498; i = int(s*SR); z[i:i+L] += r.uniform(0.5, 1)*signal.lfilter([1], a, e)*np.minimum(1, np.arange(L)[::-1]/400); s += r.choice([0.25, 0.37, 0.5])+r.normal(0, 0.01)
        return z
    while t < sec-2.5:
        if bar is None or not loop: bar = phrase(2.0)
        y[int(t*SR):int(t*SR)+len(bar)] += bar[:len(y)-int(t*SR)]; t += 2.0
    y = y[:n]/np.abs(y).max()*0.5; return np.stack([y, y], axis=1)
def late(x, s): k = int(s*SR); return np.concatenate([np.zeros((k, 2)), x[:len(x)-k]])
dry = part(5); loop = part(7, loop=True); t = np.arange(len(dry))/SR; rng = np.random.default_rng(1)
sure = lambda x: {k: v for k, v in mc.analyse_effects(x, SR, log=quiet, ai=False).items() if mc.fx_reliable(v)}; tell = lambda fx: "; ".join(mc.describe_effect(k, v) for k, v in fx.items()) or "nichts"
f = sure(dry); check("Trockene Spur: kein Effekt", not f, tell(f))
f = sure(loop); check("Wiederholter Takt: kein Effekt", not f, tell(f))
f = sure(dry+0.5*late(dry, 0.37)+0.2*late(dry, 0.74)); d = f.get("delay"); check("Delay 370 ms, 50 %, Feedback 40 %", bool(d) and abs(d["time_s"]-0.37) < 0.002 and abs(d["level"]-0.5) < 0.15 and abs(d["feedback"]-0.4) < 0.2, tell(f))
pos = t-(9+2.5*np.sin(2*np.pi*0.7*t))/1000; x = dry+0.8*np.stack([np.interp(pos, t, dry[:, c], left=0) for c in (0, 1)], axis=1)
f = sure(x); m = f.get("modulation"); check("Chorus 0,7 Hz, 2,5 ms um 9 ms", bool(m) and m["kind"] == "Chorus" and abs(m["rate_hz"]-0.7) < 0.02 and abs(m["depth_ms"]-2.5) < 0.3 and abs(m["centre_ms"]-9) < 0.3, tell(f))
pos = t-(2+1.3*np.sin(2*np.pi*0.3*t))/1000; x = dry+0.8*np.stack([np.interp(pos, t, dry[:, c], left=0) for c in (0, 1)], axis=1)
f = sure(x); m = f.get("modulation"); check("Flanger 0,3 Hz", bool(m) and m["kind"] == "Flanger" and abs(m["rate_hz"]-0.3) < 0.02, tell(f))
f = sure(dry*(1-0.68*(0.5-0.5*np.cos(2*np.pi*5.3*t)))[:, None]); m = f.get("tremolo"); check("Tremolo 5,3 Hz, 10 dB", bool(m) and abs(m["rate_hz"]-5.3) < 0.1 and abs(m["depth_db"]-10) < 3, tell(f))
h = rng.standard_normal((int(2.4*SR), 2))*10**(-3*np.arange(int(2.4*SR))/SR/1.8)[:, None]; w = np.stack([signal.fftconvolve(dry[:, 0], h[:, c])[:len(dry)] for c in (0, 1)], axis=1); w *= np.sqrt(np.mean(dry**2)/np.mean(w**2))*10**(-10/20)
f = sure(dry+w); m = f.get("reverb"); check("Hall 1,8 s bei -10 dB", bool(m) and 1.1 < m["rt60_s"] < 2.9, tell(f))
# --- programmed parts: the same note or drum hit, sample by sample on the grid
def steps(hit, step, accents=(1,), sec=36):
    y = np.zeros(int(sec*SR)+len(hit))
    for i in range(int(sec/step)): k = int(round(i*step*SR)); y[k:k+len(hit)] += hit*accents[i % len(accents)]
    y = y[:int(sec*SR)]/np.abs(y).max()*0.5; return np.stack([y, y], axis=1)
def note(f, length, decay): s = np.arange(int(length*SR))/SR; return sum(np.sin(2*np.pi*f*k*s)/k for k in range(1, 12))*np.exp(-s/decay)*np.minimum(1, s/0.002)*np.minimum(1, (length-s)/0.01)
def arp(fs, step, length, sec=36):
    y = np.zeros(int(sec*SR)+SR)
    for i in range(int(sec/step)): h = note(fs[i % len(fs)], length, 0.3); k = int(round(i*step*SR)); y[k:k+len(h)] += h
    y = y[:int(sec*SR)]/np.abs(y).max()*0.5; return np.stack([y, y], axis=1)
hat = rng.standard_normal(int(0.08*SR))*np.exp(-np.arange(int(0.08*SR))/(0.012*SR)); hat = np.diff(hat, prepend=0)
PROG = {"HiHat 1/8": steps(hat, 0.25), "HiHat 1/16 mit Akzenten": steps(hat, 0.125, (1, 0.5, 0.7, 0.5)), "Bass 1/8": steps(note(55, 0.22, 0.2), 0.25, (1, 0.6)), "Arpeggio 1/16": arp([220, 262, 330, 440], 0.125, 0.12), "Bass-Linie": arp([55, 55, 65, 49], 0.25, 0.24)}
bad = {k: tell(f) for k, f in ((k, sure(x)) for k, x in PROG.items()) if f}; check("Programmierte Muster: kein Effekt", not bad, str(bad or ""))
def played(semis, step, jitter_ms, vel, sec=36):
    """Electric piano playing one bar over and over, every note a little different in velocity or timing."""
    L = 0.8*step; t = np.arange(int(L*SR))/SR; y = np.zeros(int(sec*SR)+SR); q = np.random.default_rng(len(semis))
    for i in range(int(sec/step)):
        v = 1-vel*q.random(); k = max(0, int((0.1+i*step+q.normal(0, 1)*jitter_ms/1000)*SR)); n = semis[i % len(semis)]; f = 55*2**((n or 0)/12); h = np.sin(2*np.pi*f*t+2*np.exp(-4*t)*np.sin(6*np.pi*f*t))*np.exp(-3*t)*np.minimum(1, (L-t)/0.01)
        if n is not None and k+len(h) < len(y): y[k:k+len(h)] += h*v
    y = y[:int(sec*SR)]/np.abs(y).max()*0.5; return np.stack([y, y], axis=1)
MAN = {"Anschlag": played([31, 22, 27, 31], 0.34, 0, 0.5), "Timing 1 ms": played([31, None, 24, 24, 31, None, None, 19], 0.14, 1, 0), "beides": played([31, None, 24, 19], 0.37, 3, 0.5)}          # the last two counted as a flanger before _pulse_at
bad = {k: tell(f) for k, f in ((k, sure(x)) for k, x in MAN.items()) if f}; check("Muster mit kleinen Abweichungen: kein Effekt", not bad, str(bad or ""))
# --- several references, profiles of older versions
a, b = dict(time_s=0.3, level=0.3, feedback=0.1, confidence=0.9, method="Messung"), dict(time_s=0.5, level=0.2, feedback=0.3, confidence=0.6, method="Messung")
m = mc.merge_effects([dict(delay=b), dict(delay=a)])["delay"]; check("Mehrere Referenzen: eine echte Delay-Zeit, kein Mittelwert", m["time_s"] == 0.3 and m["feedback"] == 0.1, str(m))
check("Alte Messungen gelten als unsicher", not mc.fx_reliable(dict(confidence=0.95, method="KI")) and not mc.fx_reliable(dict(confidence=0.95)) and mc.fx_reliable(a))
ref = dict(fx=dict(delay=a, reverb=dict(rt60_s=1.0, wet=0.1, confidence=0.9, method="KI"))); check("Im Mix zählt nur sicher Erkanntes", set(mx.role_fx(ref, 1.0)) == {"delay"} and not mx.role_fx(ref, 0.0), str(mx.role_fx(ref, 1.0)))
finish()
