"""Small numpy factor-analysis kit (numpy only; no factor_analyzer or sklearn needed).
paf: iterated principal-axis factoring on a correlation (or similarity) matrix.
varimax, oblimin: rotations (oblimin via the GPA algorithm of Bernaards & Jennrich 2005, gamma=0 = quartimin).
parallel_analysis: Horn's PA on PCA and on SMC-reduced eigenvalues. tucker: congruence with best match.
icc2: ICC(2,1) and ICC(2,k) (Shrout & Fleiss) on a complete targets x raters matrix."""
import itertools
import numpy as np


def nearest_pd(R, eps=1e-6):
    w, V = np.linalg.eigh((R + R.T) / 2)
    w = np.clip(w, eps, None)
    R2 = V @ np.diag(w) @ V.T
    d = np.sqrt(np.diag(R2))
    return R2 / np.outer(d, d)


def smc(R):
    try: inv = np.linalg.inv(R)
    except np.linalg.LinAlgError: inv = np.linalg.pinv(R)
    s = 1 - 1 / np.diag(inv)
    return np.clip(s, 0.01, 0.995)


def paf(R, k, iters=500, tol=1e-6):
    """Return unrotated loadings (p x k), communalities, converged flag."""
    R = np.array(R, float)
    h = smc(nearest_pd(R))
    for it in range(iters):
        Rr = R.copy(); np.fill_diagonal(Rr, h)
        w, V = np.linalg.eigh(Rr)
        idx = np.argsort(w)[::-1][:k]
        L = V[:, idx] * np.sqrt(np.clip(w[idx], 0, None))
        h_new = np.clip((L ** 2).sum(1), 0.001, 0.999)
        if np.max(np.abs(h_new - h)) < tol: h = h_new; return L, h, True
        h = h_new
    return L, h, False


def varimax(L, gamma=1.0, iters=500, tol=1e-8):
    p, k = L.shape
    if k < 2: return L.copy(), np.eye(k)
    # Kaiser normalisation
    hn = np.sqrt((L ** 2).sum(1, keepdims=True)); hn[hn == 0] = 1
    A = L / hn
    T = np.eye(k); d = 0
    for _ in range(iters):
        Lam = A @ T
        u, s, vt = np.linalg.svd(A.T @ (Lam ** 3 - (gamma / p) * Lam @ np.diag((Lam ** 2).sum(0))))
        T = u @ vt
        d_new = s.sum()
        if d_new < d * (1 + tol): break
        d = d_new
    return (A @ T) * hn, T


def oblimin(L, gamma=0.0, iters=1000, tol=1e-6, normalize=False):
    """GPA oblique rotation. Returns pattern loadings, factor correlation Phi. No Kaiser normalisation by default
    (as GPArotation/psych): normalising blows up near-zero-communality items and distorts Phi."""
    p, k = L.shape
    if k < 2: return L.copy(), np.eye(1)
    hn = np.sqrt((L ** 2).sum(1, keepdims=True)); hn[hn == 0] = 1
    if not normalize: hn = np.ones_like(hn)
    A = L / hn
    N = np.ones((k, k)) - np.eye(k)
    C = np.eye(p) - gamma / p * np.ones((p, p))

    def crit(Lam):
        L2 = Lam ** 2
        X = C @ L2 @ N
        return (L2 * X).sum() / 4, Lam * X

    T = np.eye(k); al = 1.0
    Lam = A @ np.linalg.inv(T).T
    f, Gq = crit(Lam)
    G = -(Lam.T @ Gq @ np.linalg.inv(T)).T
    for _ in range(iters):
        Gp = G - T @ np.diag((T * G).sum(0))
        s = np.linalg.norm(Gp)
        if s < tol: break
        al *= 2
        for _ in range(20):
            X = T - al * Gp
            Tt = X / np.sqrt((X ** 2).sum(0, keepdims=True))
            Lt = A @ np.linalg.inv(Tt).T
            ft, Gqt = crit(Lt)
            if ft < f - 0.5 * s ** 2 * al: break
            al /= 2
        T, Lam, f, Gq = Tt, Lt, ft, Gqt
        G = -(Lam.T @ Gq @ np.linalg.inv(T)).T
    Phi = T.T @ T
    return Lam * hn, Phi


def align_signs(L):
    """Flip each factor so that its largest-|loading| item loads positively; order by variance."""
    L = L.copy()
    for j in range(L.shape[1]):
        if L[np.argmax(np.abs(L[:, j])), j] < 0: L[:, j] *= -1
    order = np.argsort(-(L ** 2).sum(0))
    return L[:, order], order


def parallel_analysis(X, n_iter=500, q=95, seed=0):
    """X: n x p data (no missing). Returns dict with observed and random eigenvalues and suggested k (PCA, FA)."""
    rng = np.random.default_rng(seed)
    n, p = X.shape
    R = np.corrcoef(X, rowvar=False)
    ev_pca = np.sort(np.linalg.eigvalsh(R))[::-1]
    Rr = R.copy(); np.fill_diagonal(Rr, smc(nearest_pd(R)))
    ev_fa = np.sort(np.linalg.eigvalsh(Rr))[::-1]
    rp, rf = [], []
    for _ in range(n_iter):
        Z = rng.standard_normal((n, p))
        Rz = np.corrcoef(Z, rowvar=False)
        rp.append(np.sort(np.linalg.eigvalsh(Rz))[::-1])
        Rzr = Rz.copy(); np.fill_diagonal(Rzr, smc(nearest_pd(Rz)))
        rf.append(np.sort(np.linalg.eigvalsh(Rzr))[::-1])
    tp, tf = np.percentile(rp, q, axis=0), np.percentile(rf, q, axis=0)

    def first_fail(o, t):
        k = 0
        while k < len(o) and o[k] > t[k]: k += 1
        return k
    return {"ev_pca": ev_pca, "thr_pca": tp, "k_pca": first_fail(ev_pca, tp),
            "ev_fa": ev_fa, "thr_fa": tf, "k_fa": first_fail(ev_fa, tf)}


def phi(a, b):
    d = np.sqrt((a ** 2).sum() * (b ** 2).sum())
    return float((a * b).sum() / d) if d > 0 else float("nan")


def tucker(L, T):
    """Congruence of each column of target T (p x m) with its best-matched column of L (p x k), sign-free,
    one-to-one (brute-force over assignments; k, m <= 8). Returns list of (target_col, L_col, phi) and mean |phi|."""
    k, m = L.shape[1], T.shape[1]
    C = np.array([[phi(L[:, i], T[:, j]) for j in range(m)] for i in range(k)])
    best = None
    if k >= m:
        for perm in itertools.permutations(range(k), m):
            s = sum(abs(C[perm[j], j]) for j in range(m))
            if best is None or s > best[0]: best = (s, [(j, perm[j], C[perm[j], j]) for j in range(m)])
    else:
        for perm in itertools.permutations(range(m), k):
            s = sum(abs(C[i, perm[i]]) for i in range(k))
            if best is None or s > best[0]: best = (s, [(perm[i], i, C[i, perm[i]]) for i in range(k)])
    pairs = sorted(best[1])
    return pairs, float(np.mean([abs(x[2]) for x in pairs])), C


def icc2(Y):
    """Y: n targets x k raters, complete. Returns ICC(2,1), ICC(2,k)."""
    n, k = Y.shape
    if n < 2 or k < 2: return float("nan"), float("nan")
    gm = Y.mean()
    msr = k * ((Y.mean(1) - gm) ** 2).sum() / (n - 1)
    msc = n * ((Y.mean(0) - gm) ** 2).sum() / (k - 1)
    sse = ((Y - Y.mean(1, keepdims=True) - Y.mean(0, keepdims=True) + gm) ** 2).sum()
    mse = sse / ((n - 1) * (k - 1))
    i1 = (msr - mse) / (msr + (k - 1) * mse + k * (msc - mse) / n)
    ik = (msr - mse) / (msr + (msc - mse) / n)
    return float(i1), float(ik)


def factor_scores(Z, L, Phi=None):
    """Thurstone regression scores. Z: n x p standardised data, L: p x k loadings (pattern)."""
    R = np.corrcoef(Z, rowvar=False)
    S = L if Phi is None else L @ Phi        # structure
    W = np.linalg.pinv(nearest_pd(R)) @ S
    return Z @ W
