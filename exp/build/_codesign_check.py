import math
Ea=85000.0; k8=4.576e-3; T8=281.15; DAYS=14
LIM=-math.log(0.90)
kstar=LIM/DAYS
invT = 1/T8 - math.log(kstar/k8)/(Ea/8.314)
Tstar = 1/invT
print("limit int k dt <= %.5f ; k* = %.6f /day" % (LIM, kstar))
print("T* = %.3f C" % (Tstar-273.15))
def Hb(p): return -p*math.log2(p)-(1-p)*math.log2(1-p)
p=0.15; C=1-Hb(p)
print("BSC p=%.2f  Hb=%.5f  C=%.5f bit/use" % (p, Hb(p), C))
LO=2.0; STEP=0.5
res={}
for tag,shift in (("A no-correction",0.0),("B +0.5 correction",0.5)):
    Tup=Tstar-273.15-shift
    M=math.ceil((Tup-LO)/STEP)
    n=math.ceil(math.log2(M)/C)
    res[tag]=(Tup,M,n)
    print("  %-20s Tup=%.2f  M=%d  log2M=%.4f  n=%d" % (tag,Tup,M,math.log2(M),n))
REPORT=56; PRICE=0.15
print("")
print("reports=%d price=%.2f" % (REPORT,PRICE))
for tag,(Tup,M,n) in res.items():
    print("  %-20s uses=%d cost=%.2f" % (tag,REPORT*n,REPORT*n*PRICE))
print("")
print("=== error paths (cost in CNY) ===")
def cost(n): return REPORT*n*PRICE
cands=[
 ("correct (B)", 11),
 ("forget +0.5 (A)", 12),
 ("forget Arrhenius (use 8C)", math.ceil(math.log2(math.ceil((8-0.5-2)/0.5))/C)),
 ("C=1-p=0.85", math.ceil(math.log2(19)/0.85)),
 ("C=0.50", math.ceil(math.log2(19)/0.50)),
 ("full range 0-20C", math.ceil(math.log2(math.ceil((20-2)/0.5))/C)),
]
for tag,n in cands:
    print("  %-28s n=%3d  cost=%7.2f" % (tag,n,cost(n)))
print("  %-28s          cost=%7.2f" % ("no ceil", 56*(math.log2(19)/C)*PRICE))
