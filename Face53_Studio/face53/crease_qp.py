"""Small strictly convex QP; Hildreth dual projected coordinate ascent.
All units mm. No SciPy. Validate finite primal solution, feasibility, KKT residual;
failure raises rather than writing an approximation or replacing with a fallback.
"""
import numpy as np
def solve_qp(H,M,b,cap=1.25):
 n=len(H);G=np.row_stack([M,np.eye(n),-np.eye(n)]);d=np.r_[b,np.zeros(n),np.full(n,-cap)]
 # Handle repeated vertices/duplicate constraints without ill-conditioned KKT solves.
 rows={}
 for i,row in enumerate(G):
  key=tuple(np.round(row,10));old=rows.get(key)
  if old is None or d[old]<d[i]:rows[key]=i
 ind=np.array(list(rows.values()));G=G[ind];d=d[ind]
 order=np.argsort(d)[::-1];G=G[order];d=d[order]
 A=np.linalg.solve(H,G.T).T.copy();D=np.einsum('ij,ij->i',G,A);L=np.zeros(len(G));x=np.zeros(n)
 if not np.isfinite(D).all() or min(D)<1e-12:raise ValueError('Degenerate native crease depth constraint')
 for epoch in range(2400):
  for i in range(len(G)):
   dl=max(-L[i],(d[i]-np.dot(G[i],x))/D[i])
   if abs(dl)>1e-12:L[i]+=dl;x+=dl*A[i]
  if epoch%8==0:
   res=G@x-d
   if min(res)>=-3e-7 and np.max(np.abs(res[L>1e-8]),initial=0)<=3e-7 and np.max(np.abs(H@x-G.T@L))<2e-7:
    return x
 raise ValueError('Crease QP failed feasibility/KKT or exceeds permitted source-relative relief')
