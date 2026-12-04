# -*- coding: utf-8 -*-
"""Aplicación de generación de columnas para el TP de Modelado y Optimización.
Requiere PySCIPOpt. Ver README.md para formulación, supuestos y ejecución.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import product
from pathlib import Path
from typing import Optional, Iterable
import argparse, csv, json, math, time

try:
    from pyscipopt import Model, Pricer, quicksum, SCIP_PARAMSETTING, SCIP_RESULT
except ImportError:  # permite importar y ejecutar tests de parser sin SCIP
    Model = None
    Pricer = object
    quicksum = None
    SCIP_PARAMSETTING = None
    SCIP_RESULT = None


@dataclass(frozen=True)
class Diseno:
    c: int
    w: int
    u: int
    a: tuple[int, ...]
    alpha: tuple[float, ...]
    k: float
    origen: str = "original"

    def cumple_tradeoff(self, gamma: float, tol: float = 1e-9) -> bool:
        return sum(x*y for x, y in zip(self.alpha, self.a)) + gamma*self.w + tol >= self.k*self.c

    def clave(self):
        return (self.c, self.w, self.u, self.a)


@dataclass
class Instancia:
    n: int
    m: int
    beta: float
    b: tuple[int, ...]
    disenos: list[Diseno]
    gamma: float
    alpha: tuple[tuple[float, ...], ...]
    k: tuple[float, ...]
    k0: float = 1.0
    delta: float = 1.2
    c_bar: float = 1.0

    @property
    def alpha_nuevo(self):
        bbar = sum(self.b)/len(self.b)
        return tuple(bbar/bi for bi in self.b)

    def k_nuevo(self, c: int) -> float:
        return self.k0*(c/self.c_bar)**self.delta

    def diseno_nuevo(self, c: int, w: int, a: Iterable[int], u: int = 50) -> Diseno:
        return Diseno(int(c), int(w), int(u), tuple(map(int, a)), self.alpha_nuevo,
                      self.k_nuevo(int(c)), "generado")


def leer_instancia(path_instancia: str) -> Instancia:
    """Lee el formato serializado por generate_instance.py y valida dimensiones."""
    p = Path(path_instancia)
    if not p.is_file():
        raise FileNotFoundError(path_instancia)
    vals = {}; b = {}; rawd = {}; a = {}; alpha = {}; kval = {}; gamma = None
    with p.open(encoding="utf-8") as f:
        for ln, line in enumerate(f, 1):
            s = line.strip()
            if not s or s.startswith("#"): continue
            t = s.split(); tag = t[0].upper()
            try:
                if tag in ("N", "M", "BETA"): vals[tag] = float(t[1])
                elif tag == "B": b[int(t[1])-1] = int(t[2])
                elif tag == "DISENO": rawd[int(t[1])-1] = (int(t[2]), int(t[3]), int(t[4]))
                elif tag == "A": a[(int(t[1])-1, int(t[2])-1)] = int(t[3])
                elif tag == "GAMMA": gamma = float(t[1])
                elif tag == "ALPHA": alpha[(int(t[1])-1, int(t[2])-1)] = float(t[3])
                elif tag == "K": kval[int(t[1])-1] = float(t[2])
            except (ValueError, IndexError) as e:
                raise ValueError(f"Línea {ln} mal formada: {s}") from e
    if "N" not in vals or "M" not in vals or "BETA" not in vals:
        raise ValueError("Faltan N, M o BETA")
    n, m = int(vals["N"]), int(vals["M"])
    if set(b) != set(range(m)) or set(rawd) != set(range(n)):
        raise ValueError("Datos B o DISENO incompletos")
    if set(a) != {(i,j) for i in range(m) for j in range(n)}:
        raise ValueError("Matriz A incompleta")
    bs = tuple(b[i] for i in range(m)); cbar = sum(rawd[j][0] for j in range(n))/n
    if gamma is None:
        raise ValueError("La instancia no contiene GAMMA")
    if set(alpha) != {(i,j) for i in range(m) for j in range(n)} or set(kval) != set(range(n)):
        raise ValueError("Faltan parámetros ALPHA o K")
    mat_alpha = tuple(tuple(alpha[(i,j)] for j in range(n)) for i in range(m))
    ks = tuple(kval[j] for j in range(n))
    ds = []
    for j in range(n):
        cj,wj,uj = rawd[j]
        ds.append(Diseno(cj,wj,uj,tuple(a[(i,j)] for i in range(m)),
                         tuple(mat_alpha[i][j] for i in range(m)),ks[j]))
    # El generador original utiliza k0=1 y delta=1.2; c_bar se conserva al expandir.
    return Instancia(n,m,float(vals["BETA"]),bs,ds,float(gamma),mat_alpha,ks,1.0,1.2,cbar)


def _require_scip():
    if Model is None: raise RuntimeError("PySCIPOpt no está instalado. Ejecutá: pip install pyscipopt")


def catalogo_inicial(path_instancia: str, max_columnas: int = 12) -> list[Diseno]:
    """Filtra por trade-off (opción A) y toma hasta max_columnas por beneficio."""
    ins = leer_instancia(path_instancia)
    validos = [d for d in ins.disenos if d.cumple_tradeoff(ins.gamma)]
    validos.sort(key=lambda d: (d.c, -sum(d.a)), reverse=True)
    return validos[:max(1, max_columnas)]


def _agregar_variable_primal(model, d: Diseno, idx: int, cons_rec, vtype="C"):
    x = model.addVar(name=f"x_{idx}", vtype=vtype, lb=0, ub=d.u, obj=d.c)
    for i, con in enumerate(cons_rec): model.addConsCoeff(con, x, d.a[i])
    return x


def _modelo_primal(ins: Instancia, catalogo: list[Diseno], entero=False, nombre="maestro_primal"):
    _require_scip(); model = Model(nombre)
    model.setMaximize()
    xs=[]
    for j,d in enumerate(catalogo):
        xs.append(model.addVar(name=f"x_{j}", vtype="I" if entero else "C", lb=0, ub=d.u, obj=d.c))
    cons=[]
    # Las filas deben ser modificables: el pricing agregará coeficientes más tarde.
    # Un ancla fijada en cero evita filas inicialmente vacías si no hay columnas.
    for i in range(ins.m):
        anchor = model.addVar(name=f"anchor_{i}", vtype="C", lb=0.0, ub=0.0, obj=0.0)
        lhs = quicksum(catalogo[j].a[i]*xs[j] for j in range(len(catalogo))) + anchor
        cons.append(model.addCons(lhs <= ins.b[i], name=f"recurso_{i}", modifiable=True))
    return model, cons, xs


def _duales_recursos(model, cons):
    """Devuelve duales de filas de recursos; una fila ausente equivale a dual cero."""
    duales=[]
    for con in cons:
        duales.append(0.0 if con is None else float(model.getDualsolLinear(con)))
    return duales


def _solucion(model, xs):
    sol=model.getBestSol()
    if sol is None: return None, None
    return float(model.getSolObjVal(sol)), [float(model.getSolVal(sol,x)) for x in xs]


def _solucion_con_cero_factible(model, xs, ins):
    """Usa la mejor solución de SCIP; si no existe, conserva x=0 cuando es factible."""
    obj, vals = _solucion(model, xs)
    if obj is not None:
        return obj, vals, "scip"
    if all(bi >= 0 for bi in ins.b):
        return 0.0, [0.0 for _ in xs], "cero_factible"
    return None, None, "sin_incumbente"


def _pricing_exact(ins: Instancia, duales: Iterable[float], existentes: list[Diseno], segundos: float,
                   tolerancia: float=1e-7, modo: str="primal") -> tuple[Optional[Diseno], float, str]:
    """Pricing MILP exacto sobre c=10..100, w=1..5, a_i=0..30.
    Una cota u=50 domina a cotas menores para un mismo (c,w,a).
    """
    _require_scip(); inicio=time.monotonic(); pi=list(duales); model=Model("pricing_exacto")
    model.hideOutput()
    rem=max(0.01, segundos); model.setRealParam("limits/time", rem)
    z={c:model.addVar(vtype="B",name=f"zc_{c}") for c in range(10,101)}
    y={w:model.addVar(vtype="B",name=f"yw_{w}") for w in range(1,6)}
    v={(i,r):model.addVar(vtype="B",name=f"a_{i}_{r}") for i in range(ins.m) for r in range(31)}
    model.addCons(quicksum(z.values())==1); model.addCons(quicksum(y.values())==1)
    for i in range(ins.m): model.addCons(quicksum(v[i,r] for r in range(31))==1)
    c_expr=quicksum(c*z[c] for c in z); w_expr=quicksum(w*y[w] for w in y)
    a_expr=[quicksum(r*v[i,r] for r in range(31)) for i in range(ins.m)]
    k_expr=quicksum(ins.k_nuevo(c)*c*z[c] for c in z)
    trade=quicksum(ins.alpha_nuevo[i]*a_expr[i] for i in range(ins.m))+ins.gamma*w_expr
    model.addCons(trade >= k_expr, name="tradeoff")
    # Excluir patrones ya existentes, incluyendo los originales con a negativo.
    for h,d in enumerate(existentes):
        if d.u == 50 and 10 <= d.c <= 100 and 1 <= d.w <= 5 and all(0 <= q <= 30 for q in d.a):
            expr=z[d.c]+y[d.w]+quicksum(v[i,d.a[i]] for i in range(ins.m))
            model.addCons(expr <= ins.m+1, name=f"nogood_{h}")
    rc_expr = c_expr-quicksum(pi[i]*a_expr[i] for i in range(ins.m))
    # En el dual, la violación de la fila está ponderada por u_j.
    model.setObjective((50.0*rc_expr if modo == "dual" else rc_expr), "maximize")
    model.optimize()
    status=model.getStatus(); obj=None; nuevo=None
    if model.getNSols()>0:
        sol=model.getBestSol(); obj=float(model.getSolObjVal(sol))
        cc=max(z,key=lambda q:model.getSolVal(sol,z[q])); ww=max(y,key=lambda q:model.getSolVal(sol,y[q]))
        aa=tuple(max(range(31),key=lambda r:model.getSolVal(sol,v[i,r])) for i in range(ins.m))
        cand=ins.diseno_nuevo(cc,ww,aa,50)
        if cand.cumple_tradeoff(ins.gamma): nuevo=cand
    # Los diseños originales válidos que no entraron en N_base también pertenecen
    # al universo conocido y deben poder ingresar mediante pricing.
    claves={d.clave() for d in existentes}
    for original in ins.disenos:
        if original.clave() not in claves and original.cumple_tradeoff(ins.gamma):
            rc_original=original.c-sum(pi[i]*original.a[i] for i in range(ins.m))
            score_original=original.u*rc_original if modo == "dual" else rc_original
            if score_original > (obj if obj is not None else float("-inf")):
                nuevo=original; obj=score_original
    return nuevo, (float(obj) if obj is not None else float("-inf")), status


def resolver_GC_relajado(modelo, catalogo):
    """Resuelve maestro LP y devuelve duales de recursos y solución continua."""
    model,cons,xs=modelo
    model.optimize(); status=model.getStatus()
    if model.getNSols()==0: return {"duales":None,"objetivo":None,"variables":None,"estado":str(status)}
    return {"duales":_duales_recursos(model, cons),
            "objetivo":float(model.getObjVal()),"variables":[float(model.getVal(x)) for x in xs],"estado":str(status)}


def _cota_dual_segura(model):
    try:
        if str(model.getStatus()).lower() == "unknown":
            return None
        value = float(model.getDualbound())
        return value if math.isfinite(value) and abs(value) < 1e+18 else None
    except Exception:
        return None


def _resolver_primal(ins, limite, imprimir=False):
    """CG primal manual. Reconstruye el maestro en cada iteración para evitar
    coeficientes agregados sobre restricciones transformadas/obsoletas.
    Reserva 30% del tiempo para el MIP final y conserva incumbente + cota.
    """
    start=time.monotonic(); deadline=start+float(limite)
    fase_cg_deadline=start+0.70*float(limite)
    cat=catalogo_inicial_from_instance(ins)
    historial=[]; iteraciones=0; estado_cg="sin_iniciar"; lp_bound=None
    while time.monotonic() < fase_cg_deadline-0.05:
        rem=fase_cg_deadline-time.monotonic()
        if rem <= 0.10: break
        lp, cons, xs = _modelo_primal(ins, cat, False, "cg_primal_lp")
        lp.setPresolve(SCIP_PARAMSETTING.OFF)
        lp.setRealParam("limits/time", rem)
        lp.optimize(); estado_cg=str(lp.getStatus())
        if lp.getNSols()==0:
            break
        zlp=float(lp.getObjVal()); pi=_duales_recursos(lp,cons)
        historial.append(zlp); lp_bound=_cota_dual_segura(lp); iteraciones+=1
        rem=fase_cg_deadline-time.monotonic()
        if rem <= 0.10: break
        nuevo,rc,pstatus=_pricing_exact(ins,pi,cat,rem,modo="primal")
        if nuevo is None or rc<=1e-7:
            if pstatus == "optimal": estado_cg="optimal_pricing"
            else: estado_cg=f"pricing_{pstatus}"
            break
        if nuevo.clave() in {d.clave() for d in cat}:
            estado_cg="pricing_patron_repetido"; break
        cat.append(nuevo)
    rem=max(0.0,deadline-time.monotonic())
    mip,mc,mx=_modelo_primal(ins,cat,True,"cg_primal_mip")
    mip.setPresolve(SCIP_PARAMSETTING.DEFAULT)
    if rem>0.02:
        mip.setRealParam("limits/time",rem); mip.optimize()
    obj,vals,fuente=_solucion_con_cero_factible(mip,mx,ins); st=str(mip.getStatus())
    if imprimir: _exportar(mip,obj,vals,"cg_primal")
    return {"objetivo":obj,"fuente_objetivo":fuente,
            "cota_dual":(historial[-1] if historial and estado_cg=="optimal_pricing" else None),
            "restricciones":mip.getNConss(),"variables":mip.getNVars(),"estado":st,"estado_cg":estado_cg,
            "columnas":len(cat),"iteraciones":iteraciones,"zlp":historial,
            "tiempo":time.monotonic()-start,"catalogo":cat}


def catalogo_inicial_from_instance(ins: Instancia, max_columnas=12):
    validos=[d for d in ins.disenos if d.cumple_tradeoff(ins.gamma)]
    validos.sort(key=lambda d:(d.c,-sum(d.a)),reverse=True)
    return validos[:max(1,max_columnas)]


def _modelo_dual_restringido(ins, cat):
    model=Model("cg_dual_lp"); model.setMinimize()
    pi=[model.addVar(name=f"pi_{i}",lb=0,obj=ins.b[i]) for i in range(ins.m)]
    qs=[]
    for j,d in enumerate(cat):
        q=model.addVar(name=f"q_{j}",lb=0,obj=d.u)
        model.addCons(quicksum(d.a[i]*pi[i] for i in range(ins.m))+q>=d.c,name=f"patron_{j}")
        qs.append(q)
    return model,pi,qs


def _resolver_dual(ins, limite, imprimir=False):
    """Generación de filas en el dual, reconstruyendo el maestro por iteración.
    El pricing maximiza u*(c-pi*a), que es la violación correcta de la fila.
    """
    start=time.monotonic(); deadline=start+float(limite)
    fase_cg_deadline=start+0.70*float(limite)
    cat=catalogo_inicial_from_instance(ins); hist=[]; it=0; estado_cg="sin_iniciar"
    while time.monotonic() < fase_cg_deadline-0.05:
        rem=fase_cg_deadline-time.monotonic()
        if rem<=0.10: break
        model,pi,qs=_modelo_dual_restringido(ins,cat)
        model.setRealParam("limits/time",rem); model.optimize(); estado_cg=str(model.getStatus())
        if model.getNSols()==0: break
        z=float(model.getObjVal()); piv=[float(model.getVal(p)) for p in pi]
        hist.append(z); it+=1
        rem=fase_cg_deadline-time.monotonic()
        if rem<=0.10: break
        nuevo,score,pstatus=_pricing_exact(ins,piv,cat,rem,modo="dual")
        if nuevo is None or score<=1e-7:
            if pstatus == "optimal": estado_cg="optimal_pricing"
            else: estado_cg=f"pricing_{pstatus}"
            break
        if nuevo.clave() in {d.clave() for d in cat}:
            estado_cg="pricing_patron_repetido"; break
        cat.append(nuevo)
    rem=max(0.0,deadline-time.monotonic())
    mip,cons,xs=_modelo_primal(ins,cat,True,"cg_dual_mip")
    if rem>0.02: mip.setRealParam("limits/time",rem); mip.optimize()
    obj,vals,fuente=_solucion_con_cero_factible(mip,xs,ins); st=str(mip.getStatus())
    if imprimir: _exportar(mip,obj,vals,"cg_dual")
    return {"objetivo":obj,"fuente_objetivo":fuente,
            "cota_dual":(hist[-1] if hist and estado_cg=="optimal_pricing" else None),
            "restricciones":mip.getNConss(),"variables":mip.getNVars(),"estado":st,"estado_cg":estado_cg,
            "columnas":len(cat),"iteraciones":it,"zlp":hist,"tiempo":time.monotonic()-start,"catalogo":cat}


def _exportar(model,obj,vals,prefijo):
    out=Path("resultados"); out.mkdir(exist_ok=True)
    model.writeProblem(str(out/f"{prefijo}.cip"))
    (out/f"{prefijo}_solucion.json").write_text(json.dumps({"objetivo":obj,"variables":vals,
        "cota_dual":_cota_dual_segura(model),"estado":str(model.getStatus())},indent=2),encoding="utf-8")


def resolver_GC(path_instancia, segundos, variante="primal", imprimir_archivo=False):
    ins=leer_instancia(path_instancia)
    if segundos<=0: raise ValueError("segundos debe ser positivo")
    if variante=="primal": r=_resolver_primal(ins,float(segundos),imprimir_archivo)
    elif variante=="dual": r=_resolver_dual(ins,float(segundos),imprimir_archivo)
    else: raise ValueError("variante debe ser 'primal' o 'dual'")
    return r["objetivo"],r["restricciones"],r["variables"]


def resolver_GC_entero(modelo, catalogo, segundos):
    """Resuelve el IP maestro sobre el catálogo acumulado.
    `modelo` debe ser una Instancia (resultado de leer_instancia).
    """
    if not isinstance(modelo, Instancia):
        raise TypeError("modelo debe ser una Instancia")
    mip, cons, xs = _modelo_primal(modelo, list(catalogo), True, "maestro_entero")
    if segundos > 0:
        mip.setRealParam("limits/time", float(segundos)); mip.optimize()
    obj, vals = _solucion(mip, xs)
    return {"objetivo": obj, "variables": vals, "restricciones": mip.getNConss(),
            "cantidad_variables": mip.getNVars(), "estado": str(mip.getStatus())}


def resolver_GC_pricing(modelo, valores_duales):
    """Resuelve pricing exacto. `modelo` es Instancia o ruta; retorna patrón o None."""
    ins = leer_instancia(modelo) if isinstance(modelo, (str, Path)) else modelo
    if not isinstance(ins, Instancia): raise TypeError("modelo debe ser Instancia o ruta")
    nuevo, rc, estado = _pricing_exact(ins, valores_duales, catalogo_inicial_from_instance(ins), 60.0)
    return nuevo if nuevo is not None and rc > 1e-7 else None


class PanelesPricer(Pricer):
    """Pricer SCIP. Las restricciones se transforman en pricerinit, como exige SCIP."""
    def __init__(self, ins, catalogo, xvars, cons_rec, deadline):
        self.ins=ins; self.catalogo=catalogo; self.xvars=xvars
        self.cons_rec=list(cons_rec); self.iteraciones=0; self.deadline=deadline
        self.terminado_exactamente=False; self.estado_pricing="sin_iniciar"

    def pricerinit(self):
        self.cons_rec=[self.model.getTransformedCons(c) for c in self.cons_rec]

    def pricerredcost(self):
        model=self.model
        rem=self.deadline-time.monotonic()
        if rem<=0.05:
            self.estado_pricing="timelimit"
            return {"result":SCIP_RESULT.DIDNOTRUN}
        pi=_duales_recursos(model,self.cons_rec)
        nuevo,rc,pstatus=_pricing_exact(self.ins,pi,self.catalogo,rem,modo="primal")
        self.estado_pricing=str(pstatus)
        if nuevo is not None and rc>1e-7 and nuevo.clave() not in {d.clave() for d in self.catalogo}:
            x=model.addVar(name=f"x_native_{len(self.catalogo)}",vtype="C",lb=0,ub=nuevo.u,
                           obj=nuevo.c,pricedVar=True)
            for i,con in enumerate(self.cons_rec): model.addConsCoeff(con,x,nuevo.a[i])
            self.catalogo.append(nuevo); self.xvars.append(x); self.iteraciones+=1
            return {"result":SCIP_RESULT.SUCCESS}
        # SUCCESS significa que el pricing exacto terminó y no quedan columnas
        # con costo reducido positivo. Si agotó el tiempo, se informa DIDNOTRUN.
        if pstatus in ("optimal", "infeasible"):
            self.terminado_exactamente=True
            return {"result":SCIP_RESULT.SUCCESS}
        return {"result":SCIP_RESULT.DIDNOTRUN}

    def pricerfarkas(self):
        # x=0 satisface las restricciones de recursos (b_i >= 0), por lo que
        # el maestro inicial es factible y no debería requerir Farkas pricing.
        return {"result":SCIP_RESULT.DIDNOTRUN}


def resolver_nativo(path_instancia, segundos, imprimir_archivo=False):
    """Pricer nativo SCIP para el LP; luego resuelve el MIP sobre las columnas generadas.

    Se evita branch-and-price porque requeriría implementar también Farkas pricing
    y pricing en cada nodo. La etapa nativa compara el pricer SCIP en la relajación,
    que parte factible, y conserva el MIP final restringido a las columnas generadas.
    """
    _require_scip(); ins=leer_instancia(path_instancia); start=time.monotonic()
    deadline=start+float(segundos); lp_deadline=start+0.70*float(segundos)
    cat=catalogo_inicial_from_instance(ins)
    lp,cons,xs=_modelo_primal(ins,cat,False,"cg_nativo_lp")
    lp.setPresolve(SCIP_PARAMSETTING.OFF)
    pr=PanelesPricer(ins,cat,xs,cons,lp_deadline)
    lp.includePricer(pr,"paneles_pricer","Pricing exacto de paneles",priority=1,delay=False)
    lp_rem=max(0.02,lp_deadline-time.monotonic())
    lp.setRealParam("limits/time",lp_rem); lp.optimize()
    lp_status=str(lp.getStatus())
    lp_obj=float(lp.getObjVal()) if lp.getNSols()>0 else None
    rem=max(0.0,deadline-time.monotonic())
    mip,mc,mx=_modelo_primal(ins,cat,True,"cg_nativo_mip")
    if rem>0.02:
        mip.setRealParam("limits/time",rem); mip.optimize()
    obj,vals,fuente=_solucion_con_cero_factible(mip,mx,ins)
    if imprimir_archivo: _exportar(mip,obj,vals,"cg_nativo")
    # El LP completo proporciona una cota superior válida para el IP solo si
    # el pricer probó que no quedan costos reducidos positivos.
    cota=lp_obj if lp_status=="optimal" and pr.terminado_exactamente else None
    return {"objetivo":obj,"fuente_objetivo":fuente,"cota_dual":cota,
            "restricciones":mip.getNConss(),"variables":mip.getNVars(),"estado":str(mip.getStatus()),
            "estado_cg":f"lp_{lp_status}_pricing_{pr.estado_pricing}","columnas":len(cat),
            "iteraciones":pr.iteraciones,"zlp":[lp_obj] if lp_obj is not None else [],
            "tiempo":time.monotonic()-start}


def generar_todos_los_patrones(ins: Instancia, max_patrones=1_000_000, deadline=None):
    """Enumerador completo sin GC. Rechaza explosiones por encima del tope explícito."""
    generados=0
    for c,w in product(range(10,101),range(1,6)):
        if deadline is not None and time.monotonic() >= deadline: raise TimeoutError("Se agotó el tiempo enumerando patrones sin GC")
        k=ins.k_nuevo(c)
        for idx,a in enumerate(product(range(31),repeat=ins.m)):
            if deadline is not None and idx % 1024 == 0 and time.monotonic() >= deadline:
                raise TimeoutError("Se agotó el tiempo enumerando patrones sin GC")
            if sum(ins.alpha_nuevo[i]*a[i] for i in range(ins.m))+ins.gamma*w+1e-9 >= k*c:
                generados += 1
                if generados > max_patrones:
                    raise RuntimeError(f"La enumeración superó max_patrones={max_patrones:,}; sin GC no es abordable con este límite.")
                yield ins.diseno_nuevo(c,w,a,50)


def resolver_sin_gc(path_instancia, segundos, max_patrones=1_000_000, imprimir_archivo=False):
    """Resuelve el maestro completo si alcanza a enumerar todos los patrones.

    Si vence el tiempo o el tope durante la enumeración, conserva los patrones
    ya generados y usa el tiempo restante para buscar un incumbente factible.
    En ese caso el objetivo es una solución factible del problema original,
    pero no se informa cota dual porque el catálogo quedó incompleto.
    """
    ins=leer_instancia(path_instancia); start=time.monotonic(); deadline=start+float(segundos)
    enum_deadline=start+0.70*float(segundos)
    patterns=[]; enum_estado="completa"; enum_error=None
    try:
        for d in generar_todos_los_patrones(ins,max_patrones,enum_deadline):
            patterns.append(d)
    except TimeoutError as e:
        enum_estado="timelimit_enumeracion"; enum_error=str(e)
    except RuntimeError as e:
        enum_estado="limite_patrones"; enum_error=str(e)
    # Los originales válidos también forman parte del universo; evitar duplicados.
    seen={d.clave() for d in patterns}
    for d in ins.disenos:
        if d.cumple_tradeoff(ins.gamma) and d.clave() not in seen:
            patterns.append(d); seen.add(d.clave())
    rem=max(0.0,deadline-time.monotonic())
    model,cons,xs=_modelo_primal(ins,patterns,True,"sin_gc")
    if rem>0.02:
        model.setRealParam("limits/time",rem); model.optimize()
    obj,vals,fuente=_solucion_con_cero_factible(model,xs,ins); model_status=str(model.getStatus())
    complete=(enum_estado=="completa")
    if imprimir_archivo: _exportar(model,obj,vals,"sin_gc")
    final_status=model_status if complete else f"{enum_estado}_parcial_{model_status}"
    return {"objetivo":obj,"fuente_objetivo":fuente,"cota_dual":_cota_dual_segura(model) if complete else None,
            "restricciones":model.getNConss(),"variables":model.getNVars(),"estado":final_status,
            "estado_enumeracion":enum_estado,"columnas":len(patterns),"tiempo":time.monotonic()-start,
            "error":enum_error}


def comparar(instancias: list[str], segundos: float, imprimir_archivo=True, max_patrones=1_000_000, csv_salida="resultados/comparacion.csv"):
    filas=[]
    for path in instancias:
        ins=leer_instancia(path); base={"instancia":Path(path).name,"m":ins.m}
        metodos={}
        for nombre,fn in [("sin_gc",lambda:resolver_sin_gc(path,segundos,max_patrones,imprimir_archivo)),
                          ("cg_primal",lambda:_resolver_primal(ins,segundos,imprimir_archivo)),
                          ("cg_dual",lambda:_resolver_dual(ins,segundos,imprimir_archivo)),
                          ("cg_nativo",lambda:resolver_nativo(path,segundos,imprimir_archivo))]:
            try: metodos[nombre]=fn()
            except Exception as e:
                metodos[nombre]={"objetivo":None,"fuente_objetivo":"sin_incumbente","cota_dual":None,"restricciones":None,
                    "variables":None,"columnas":None,"iteraciones":None,"tiempo":None,
                    "estado":"error","error":str(e)}
        base["metodos"]=metodos; filas.append(base)
    Path(csv_salida).parent.mkdir(parents=True,exist_ok=True)
    cols=["instancia","m","metodo","objetivo","fuente_objetivo","cota_dual","zlp_final","restricciones","variables","columnas","iteraciones","tiempo","estado","estado_cg","error"]
    with open(csv_salida,"w",newline="",encoding="utf-8") as f:
        # Las métricas internas adicionales (catálogo, trayectoria ZLP, etc.)
        # no forman parte de la tabla CSV.
        wr=csv.DictWriter(f,fieldnames=cols,extrasaction="ignore"); wr.writeheader()
        for row in filas:
            for metodo,res in row["metodos"].items():
                zhist=res.get("zlp") or []
                wr.writerow({"instancia":row["instancia"],"m":row["m"],"metodo":metodo,
                    "zlp_final":(zhist[-1] if zhist else None),**res})
    return filas


def main():
    ap=argparse.ArgumentParser(description="Generación de columnas para paneles acústicos")
    sub=ap.add_subparsers(dest="cmd",required=True)
    for cmd in ("primal","dual","nativo","sin-gc"):
        p=sub.add_parser(cmd); p.add_argument("instancia"); p.add_argument("--segundos",type=float,default=60); p.add_argument("--exportar",action="store_true")
    p=sub.add_parser("comparar"); p.add_argument("instancias",nargs="+"); p.add_argument("--segundos",type=float,default=60); p.add_argument("--max-patrones",type=int,default=1000000)
    args=ap.parse_args()
    if args.cmd=="primal": print(_resolver_primal(leer_instancia(args.instancia),args.segundos,args.exportar))
    elif args.cmd=="dual": print(_resolver_dual(leer_instancia(args.instancia),args.segundos,args.exportar))
    elif args.cmd=="nativo": print(resolver_nativo(args.instancia,args.segundos,args.exportar))
    elif args.cmd=="sin-gc": print(resolver_sin_gc(args.instancia,args.segundos,imprimir_archivo=args.exportar))
    else: print(json.dumps(comparar(args.instancias,args.segundos,max_patrones=args.max_patrones),indent=2,default=str))

if __name__=="__main__": main()
