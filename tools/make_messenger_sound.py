"""Render the caught-snacking accent, gust, return steps and chime."""
from math import exp, sin, pi
from array import array
from pathlib import Path
import random
import sys
import wave

if __package__ in (None, ''):
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from waitingfor.tempo import delivery_seconds

def render(path):
    sr=44100
    data=[0.]*round(sr*delivery_seconds(2.52))
    def note(start, freq, length, amp, slide=0, noise=0):
        # Move each cue, retaining its pitch and attack.
        start=delivery_seconds(start)
        rng=random.Random(6)
        for i in range(int(length*sr)):
            t=i/sr
            a=2*pi*t*(freq+.5*slide*t)
            v=sin(a)+.22*sin(2.004*a)+.09*sin(3.02*a)+noise*rng.uniform(-1,1)
            data[int(sr*start)+i]+=amp*v*min(1,t/.006)*exp(-5*t/length)*min(1,(length-t)*90)
    note(.012,789,.22,.134,1670)
    note(.068,1184,.30,.11)
    note(.074,620,.145,.073,-2520,.16)
    # Band-limited breath of air, no footfalls during the first flight.
    rng=random.Random(12)
    slow=fast=0.
    gust_start=round(delivery_seconds(.311)*sr)
    gust_length=round(delivery_seconds(.595)*sr)-gust_start
    for i in range(gust_length):
        u=i/gust_length
        white=rng.uniform(-1,1)
        slow+=.038*(white-slow)
        fast+=(.36-.21*u)*(white-fast)
        data[gust_start+i]+=.125*(fast-slow)*sin(pi*u)**2*(1-.44*u)
    for t in (.584,.705,.989,1.24,1.592,1.68):
        note(t,245,.093,.067,-1370,.14)
    note(.153,980,.13,.038,1750,.14)
    note(.554,830,.17,.082,-2200)
    note(.704,659,.14,.051,1430)
    note(1.22,827,.195,.055,-2560,.21)
    note(1.418,448,.2,.048,1690)
    note(1.845,587.33,.5,.12)
    note(1.955,739.99,.50,.105)
    note(2.08,880,.43,.12)
    with wave.open(str(path),'wb') as f:
        f.setparams((1,2,sr,0,'NONE','NONE'))
        f.writeframes(array('h',(int(32767*max(-1,min(v,1))) for v in data)).tobytes())

if __name__=='__main__':
    render(Path(__file__).resolve().parents[1]/'assets'/'messenger'/'arrival.wav')
