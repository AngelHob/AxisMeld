"""Generate the livery master with Pillow. The supplied PNG is usable without Pillow or fonts."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
P=Path(__file__).resolve().parents[1]/'textures'
img=Image.new('RGB',(2048,620),'#ffb120')
d=ImageDraw.Draw(img)
ink='#112431'
def font(size,face='arialbd'):
    return ImageFont.truetype('C:/Windows/Fonts/'+face+'.ttf',size)
def label(pos,msg,size,color=ink,face='arialbd'):
    d.text(pos,msg,fill=color,font=font(size,face),anchor='lt')
d.rounded_rectangle((12,12,2036,608),radius=89,width=16,outline=ink)
d.rounded_rectangle((45,45,610,575),radius=62,fill=ink)
d.polygon([(135,355),(324,123),(514,355),(412,355),(324,246),(232,355)],fill='#fff8de')
for j in (378,434):
    d.line([(124,j),(224,j),(323,j+24),(416,j),(522,j)],fill='#30e6db',width=28,joint='curve')
label((678,87),'TIDE',313)
label((1505,87),'07',316)
d.rectangle((1437,83,1458,329),fill=ink)
d.rectangle((683,382,1910,398),fill=ink)
label((678,438),'O C E A N I C    R E S E A R C H',68)
for j in range(3):
    x=1692+j*75
    d.polygon([(x,518),(x+45,518),(x+90,432),(x+45,432)],fill=ink)
img.save(P/'HullMark.png')
