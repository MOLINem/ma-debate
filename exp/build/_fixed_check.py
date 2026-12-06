import math
print("="*88); print("REVISED PROBLEM - NUMERICAL VERIFICATION"); print("="*88)

print("\n[GATE 1] 5 inspectors x 3 batches, each batch >=2 inspectors; can cover >=6 batches?")
tot=5*3; maxcov=tot//2
print("  forall>exists: total %d insp, each batch>=2 -> max %d batches -> %s" % (tot,maxcov,"TRUE" if maxcov>=6 else "FALSE"))
print("  exists>forall: 3 batches by everyone -> cover <=3 -> FALSE")
print("  => opposite booleans, gate has discriminating power")

print("\n[GATE 2]")
Dh=2e-4; L=8e-3; Re=800.0; Pr=6.13; kf=0.598; q=52400.0
Gz=Dh/L*Re*Pr
Nu=3.66+0.0668*Gz/(1+0.04*Gz**(2/3))
dT=q*Dh/(kf*Nu)
print("  Gz=%.2f  Nu=%.3f  dT_w=%.4f K -> bin 2.5" % (Gz,Nu,dT))
print("  margin: to 2.00 %.1f%%   to 2.50 %.1f%%" % ((dT-2.00)/2.00*100,(2.50-dT)/2.50*100))
for name,nu in (("Hausen-constTw",3.66+0.085*Gz/(1+0.047*Gz**(2/3))),
                ("SiederTate",1.86*Gz**(1/3)),("Nu=4.36",4.36)):
    d=q*Dh/(kf*nu)
    print("    alt %-16s Nu=%6.2f dT=%6.3f -> %s" % (name,nu,d,"same bin" if 2.00<d<=2.50 else "FLIPS"))

print("\n[GATE 3]")
xbar=0.400; s=0.535; n=6
t=xbar/(s/math.sqrt(n))
print("  t=%.4f  vs t_cr(0.95,5)=2.015 and z=1.645" % t)
print("  t<t_cr -> not reject -> k=1.00 ; if misuse z -> reject -> k=1.04")
print("  margin: to z %.1f%%  to t_cr %.1f%%" % ((t-1.645)/1.645*100,(2.015-t)/2.015*100))

print("\n[MAIN RING] 25 batches, pass iff E_i/k <= 1.00 (inclusive)")
E=[0.95,0.97,0.99,0.96,0.98,1.00,0.94,0.93,0.99,0.97,
   0.96,0.98,0.95,0.99,0.97,0.96,0.94,0.98,0.99,0.95,
   0.97,0.96,1.01,1.015,1.02]
print("  n=%d" % len(E))
for k in (1.00,1.02,1.04):
    bad=[e for e in E if e/k>1.00]
    rate=100*(len(E)-len(bad))/len(E)
    print("  k=%.2f: bad=%d  pass_rate=%5.1f%%  score=floor(%.1f/5)=%d" % (k,len(bad),rate,rate,int(rate//5)))
print("\n  ANSWER = 17 ; wrong k -> 20 ; gap 3 bins = 3x precision")
print("  17 is 0.5 away from both 16.5 and 17.5")
