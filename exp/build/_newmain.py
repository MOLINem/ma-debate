import math
E=[0.95,0.97,0.99,0.96,0.98,1.00,0.94,0.93,0.99,0.97,
   0.96,0.98,0.95,0.99,0.97,0.96,0.94,0.98,0.99,0.95,
   0.97,0.96,1.01,1.015,1.02]
def score(dTbin, k):
    thr = k*(dTbin/2.5)
    bad=[e for e in E if e>thr]
    rate=100*(25-len(bad))/25
    return int(rate//5), len(bad), rate, thr
print("新判据: 合格 iff E_i <= k * (dT_report/2.5)")
print()
for tag,dtbin,k in (("正确",2.5,1.00),("k误用1.02",2.5,1.02),("k误用1.04",2.5,1.04),
                    ("dT翻格2.0",2.0,1.00),("dT翻格0.5(bug)",0.5,1.00),
                    ("dT翻格4.0",4.0,1.00)):
    s,b,r,thr = score(dtbin,k)
    print("  %-16s dT=%s k=%.2f 阈值=%.3f 不合格=%2d 合格率=%5.1f%% 得分=%2d %s"
          % (tag,dtbin,k,thr,b,r,s,"<= 正确" if (dtbin==2.5 and k==1.00) else ""))
print()
print("判别力: 正确=17; k错->20; dT错->远小于17 ✓ 三个承重环节都进入答案")
