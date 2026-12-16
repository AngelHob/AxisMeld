"""Create an original six-second underwater sound bed and contact cue, no sample libraries."""
from math import exp, sin, pi, tau
from random import Random
from pathlib import Path
from array import array
import sys,wave
rng=Random(407)
rate=48000
N=rate*6
L=[0.]*N
R=[0.]*N
noise=high=swirl=phase=0.
for i in range(N):
    t=i/rate
    n=rng.uniform(-1,1)
    noise+=(n-noise)*.04
    high+=(n-high)*.1
    swirl+=(noise-swirl)*.004
    phase+=tau*(56+sin(1.5*t)*3+max(t-4.25,0)*3.1)/rate
    motor=.040*sin(phase)+.019*sin(phase*2)+.012*sin(phase*3+.6)
    motor*=.86+.15*sin(18*t)
    a=.84*swirl+.10*noise+.025*high+motor+.016*sin(t*tau*98)
    L[i]=a*(.95+.06*sin(.7*t))
    R[i]=a*(.97-.05*sin(.7*t))+.015*sin(t*tau*98+.75)
def ping(start,hz,mag,tail,pan,bend=0):
    offset=round(start*rate)
    for j in range(min(N-offset,int(6*tail*rate))):
        d=j/rate
        v=mag*sin(tau*hz*d*(1+bend*d))*exp(-d/tail)*min(1,d*550)
        L[offset+j]+=v*(1-pan)
        R[offset+j]+=v*(1+pan)
for t,hz in [(.27,587.33),(1.02,880),(2.025,440),(4.32,659.26),(4.67,880),(5.16,1174.66)]:
    for delay in (0,.155,.31):
        ping(t+delay,hz,.095*exp(-delay*6),.26,.18*sin(t+delay*13))
for j in range(55):
    ping(rng.uniform(0,5.96),rng.uniform(360,1600),rng.uniform(.006,.032),rng.uniform(.015,.065),rng.uniform(-.75,.75),1.8)
for t,hz,amp in [(1.76,103,.09),(3.968,214,.08),(4.209,131,.23),(4.24,735,.136),(4.282,276,.12)]:
    ping(t,hz,amp,.052,.12,-.76)
    ping(t+.015,hz*2.45,amp*.42,.021,-.15,.76)
buf=array('h')
gain=24800/max(max(map(abs,L)),max(map(abs,R)))
for i,(l,r) in enumerate(zip(L,R)):
    env=gain*min(1,i/(rate*.19),(N-i)/(rate*.36))
    buf.extend((round(env*l),round(env*r)))
if sys.byteorder=='big':buf.byteswap()
with wave.open(str(Path(__file__).resolve().parents[1]/'edit'/'Sonar.wav'),'wb') as f:
    f.setparams((2,2,rate,0,'NONE',''))
    f.writeframes(buf.tobytes())
