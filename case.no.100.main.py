import random, time
SEED, CAP, DEPOT = 123456, 30, (5000, 5000)   # SEED = NIM kamu

def make_instance(c):
    rng = random.Random(f"{SEED}-{c}")
    n = rng.randint(20, 300)
    pts = [(rng.randint(0, 10000), rng.randint(0, 10000)) for _ in range(n)]
    dem = [rng.randint(1, 5) for _ in range(n)]
    return [DEPOT] + pts, [0] + dem          # indeks 0 = depot

def dist(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])

def route_len(xy, r):
    p = [0] + r + [0]
    return sum(dist(xy[p[k]], xy[p[k + 1]]) for k in range(len(p) - 1))

def clarke_wright(xy, dem):
    n = len(xy) - 1
    sv = [(-(dist(xy[0], xy[i]) + dist(xy[0], xy[j]) - dist(xy[i], xy[j])), i, j)
          for i in range(1, n + 1) for j in range(i + 1, n + 1)]
    sv.sort()                                  # saving turun, seri: nomor titik
    rid = list(range(n + 1))                   # titik -> id rute
    routes = {i: [i] for i in range(1, n + 1)}
    load = {i: dem[i] for i in range(1, n + 1)}
    for _, i, j in sv:
        a, b = rid[i], rid[j]
        if a == b or load[a] + load[b] > CAP:
            continue
        A, B = routes[a], routes[b]
        if i not in (A[0], A[-1]) or j not in (B[0], B[-1]):
            continue
        if A[-1] != i: A.reverse()             # i jadi ekor A
        if B[0] != j:  B.reverse()             # j jadi kepala B
        A.extend(B)
        for k in B: rid[k] = a
        load[a] += load[b]
        del routes[b], load[b]
    return list(routes.values())

def two_opt(xy, r):
    p, improved = [0] + r + [0], True
    while improved:
        improved = False
        for i in range(1, len(p) - 2):
            for j in range(i + 1, len(p) - 1):
                delta = (dist(xy[p[i-1]], xy[p[j]]) + dist(xy[p[i]], xy[p[j+1]])
                         - dist(xy[p[i-1]], xy[p[i]]) - dist(xy[p[j]], xy[p[j+1]]))
                if delta < 0:
                    p[i:j+1] = reversed(p[i:j+1]); improved = True
    return p[1:-1]

def solve(c, use_2opt=False):
    xy, dem = make_instance(c)
    t0 = time.perf_counter()
    routes = clarke_wright(xy, dem)
    t_cw = time.perf_counter() - t0
    base = sum(route_len(xy, r) for r in routes)
    t_2 = 0.0
    if use_2opt:
        t1 = time.perf_counter()
        routes = [two_opt(xy, r) for r in routes]
        t_2 = time.perf_counter() - t1
    return dict(c=c, n=len(xy) - 1, routes=len(routes),
                base=base, length=sum(route_len(xy, r) for r in routes),
                t_cw=t_cw, t_2opt=t_2)


import multiprocessing as mp, os, queue

def worker(wid, tasks, out, use_2opt, crash_c, crashed):
    while True:
        c = tasks.get()
        if c is None:
            return
        out.put(("start", wid, c))
        if c == crash_c and not crashed.is_set():   # simulasi worker mati
            crashed.set(); os._exit(1)
        out.put(("done", wid, solve(c, use_2opt)))

def run_parallel(N, nworkers, use_2opt=False, crash_c=None):
    order = sorted(range(1, N + 1), key=lambda c: (-len(make_instance(c)[0]), c))
    tasks, out, crashed = mp.Queue(), mp.Queue(), mp.Event()
    for c in order: tasks.put(c)
    spawn = lambda w: mp.Process(target=worker,
                args=(w, tasks, out, use_2opt, crash_c, crashed), daemon=True)
    procs = {w: spawn(w) for w in range(nworkers)}
    for p in procs.values(): p.start()
    inflight, results, idle = {}, {}, 0
    while len(results) < N:
        try:
            kind, wid, data = out.get(timeout=0.5); idle = 0
            if kind == "start": inflight[wid] = data
            else: results[data["c"]] = data; inflight.pop(wid, None)
        except queue.Empty:
            idle += 1
            for w, p in list(procs.items()):
                if not p.is_alive():                   # worker mati
                    if w in inflight: tasks.put(inflight.pop(w))
                    procs[w] = spawn(w); procs[w].start()
            if idle >= 6:                              # jaring pengaman: tugas hilang
                for c in set(range(1, N + 1)) - set(results) - set(inflight.values()):
                    tasks.put(c)
                idle = 0
    for _ in procs: tasks.put(None)
    return results


def report(res):
    tot = sum(r["length"] for r in res.values())
    nr  = sum(r["routes"] for r in res.values())
    cs  = sum(c * r["length"] for c, r in res.items()) % 1_000_003
    return tot, nr, cs


def bonus_table(res):
    groups = {"20-99": [], "100-199": [], "200-300": []}
    for r in res.values():
        k = "20-99" if r["n"] < 100 else "100-199" if r["n"] < 200 else "200-300"
        groups[k].append(r)
    for k, g in groups.items():
        if not g:
            continue
        base, new = sum(r["base"] for r in g), sum(r["length"] for r in g)
        t_cw  = sum(r["t_cw"] for r in g)
        t_2: int   = sum(r["t_2opt"] for r in g)
        print(f"{k}: penurunan {100*(base-new)/base:.2f}% | "
              f"waktu naik {100*t_2/t_cw:.1f}% (CW {t_cw:.2f}s -> +2opt {t_2:.2f}s)")


if __name__ == "__main__": 
    N = 50
    serial = {c: solve(c, use_2opt=True) for c in range(1, N + 1)}
    par = run_parallel(N, nworkers=4, use_2opt=True, crash_c=7)   # uji worker mati
    assert report(serial) == report(par)                           # hasil harus identik
    print("total panjang, total rute, cs =", report(par))
    bonus_table(par)
    
    