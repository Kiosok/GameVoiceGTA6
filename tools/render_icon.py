"""Draw the GameVoice icon: neon sunset with sound waves, in the app's palette.

Writes docs/assets/icon.png (256 px, window and docs) and docs/assets/icon.ico
(16-256 px, EXE and installer). Each size is drawn separately so the small
taskbar icons keep only the details that stay readable.
"""
import argparse
from pathlib import Path
import sys

from PIL import Image, ImageDraw, ImageFilter

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'outputs/GameVoice'))
from neon_theme import SKY, GROUND, PINK, HOT, CYAN, YELLOW, mix, gradient

SIZES=(16,24,32,48,64,128,256)


def rgb(colour,alpha=255):
    value=int(colour[1:],16);return (value>>16&255,value>>8&255,value&255,alpha)


def draw(size):
    """One icon image of size×size, supersampled then reduced."""
    scale=8 if size<=64 else 4;n=size*scale
    detail=3 if size>=48 else 2 if size>=24 else 1
    inset=0 if size<32 else round(n*.03)
    art=Image.new('RGBA',(n,n));pen=ImageDraw.Draw(art)
    horizon=round(n*.66)
    for y in range(horizon):pen.line((0,y,n,y),fill=rgb(gradient(SKY,y/horizon)))
    pen.rectangle((0,horizon,n,n),fill=rgb(GROUND))
    # Floor grid only where it survives the reduction.
    if detail>=3:
        for i in range(-5,6):
            pen.line((n/2+i*n*.03,horizon,n/2+i*n*.2,n),fill=rgb(mix(GROUND,PINK,.55)),width=max(1,scale))
        for z in (.18,.42,.72):
            y=horizon+(n-horizon)*z
            pen.line((0,y,n,y),fill=rgb(mix(GROUND,PINK,.35+.6*z)),width=max(1,scale))
    # Setting sun with slits across its lower half.
    cx,cy,r=n/2,n*.5,n*(.25 if detail>1 else .3)
    for y in range(round(cy-r),horizon):
        half=max(0,r*r-(y-cy)**2)**.5
        pen.line((cx-half,y,cx+half,y),fill=rgb(mix(YELLOW,PINK,(y-(cy-r))/(horizon-(cy-r)))))
    gaps={3:4,2:2,1:1}[detail];span=horizon-cy
    for i in range(gaps):
        z=(i+.6)/gaps;top=cy+span*z*.92;thick=max(scale,span*(.07+.08*z))
        half=max(0,r*r-(top-cy)**2)**.5+scale
        pen.rectangle((cx-half,top,cx+half,min(horizon,top+thick)),fill=rgb(gradient(SKY,top/horizon)))
    pen.line((0,horizon,n,horizon),fill=rgb(HOT),width=max(scale,round(n*.014)))
    # Sound waves: the sun "speaks" to both sides, drawn as glowing neon tubes.
    waves=Image.new('RGBA',(n,n));tube=ImageDraw.Draw(waves)
    width=max(round(scale*1.3),round(n*(.045 if detail>1 else .07)))
    radii=(1.28,1.6) if detail>1 else (1.32,)
    for k in radii:
        box=(cx-r*k,cy-r*k,cx+r*k,cy+r*k)
        for start,end in ((-38,38),(142,218)):tube.arc(box,start,end,fill=rgb(CYAN),width=width)
    if detail>1:
        glow=waves.filter(ImageFilter.GaussianBlur(n*.018))
        art=Image.alpha_composite(art,glow)
    art=Image.alpha_composite(art,waves)
    # Rounded tile with a neon pink edge.
    mask=Image.new('L',(n,n));radius=round(n*.22)
    ImageDraw.Draw(mask).rounded_rectangle((inset,inset,n-1-inset,n-1-inset),radius=radius,fill=255)
    if detail>1:
        edge=Image.new('RGBA',(n,n));line=max(scale,round(n*.022))
        ImageDraw.Draw(edge).rounded_rectangle((inset+line/2,inset+line/2,n-1-inset-line/2,n-1-inset-line/2),
                                               radius=radius,outline=rgb(PINK),width=line)
        art=Image.alpha_composite(art,edge.filter(ImageFilter.GaussianBlur(n*.01)))
        art=Image.alpha_composite(art,edge)
    art.putalpha(Image.composite(art.getchannel('A'),Image.new('L',(n,n)),mask))
    return art.resize((size,size),Image.Resampling.LANCZOS)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT/'docs/assets')
    args=parser.parse_args()
    images=[draw(size) for size in SIZES]
    images[-1].save(args.output/'icon.png')
    images[-1].save(args.output/'icon.ico',sizes=[(s,s) for s in SIZES],append_images=images[:-1])
    print('icon.png, icon.ico:',', '.join(map(str,SIZES)))


if __name__=='__main__':main()
