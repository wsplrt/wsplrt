from PIL import Image, ImageDraw, ImageFont
import math, os
OUT="meme-overlay/web/public/demo"
os.makedirs(OUT, exist_ok=True)
def font(sz):
    for p in ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf","/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]:
        try: return ImageFont.truetype(p, sz)
        except: pass
    return ImageFont.load_default()
def make(name, bg, draw_fn, frames=16, size=(480,480)):
    imgs=[]
    for i in range(frames):
        im=Image.new("RGB", size, bg); d=ImageDraw.Draw(im); draw_fn(d, i/frames, size); imgs.append(im)
    imgs[0].save(os.path.join(OUT,name), save_all=True, append_images=imgs[1:], duration=70, loop=0, optimize=True)
    print(name, os.path.getsize(os.path.join(OUT,name)))
def bounce(color, face, label):
    def f(d,t,wh):
        w,h=wh
        y=h*0.62 - abs(math.sin(t*math.pi*2))*h*0.28
        x=w/2
        d.ellipse([x-95,y-95,x+95,y+95], fill=color, outline=(20,20,20), width=6)
        d.ellipse([x-38,y-22,x-12,y+10], fill=(20,20,20)); d.ellipse([x+12,y-22,x+38,y+10], fill=(20,20,20))
        d.arc([x-45,y+5,x+45,y+65], start=15, end=165, fill=(20,20,20), width=7)
        for dx,dy in [(-70,-86),(74,-70),(-88,10),(80,42)]:
            d.text((x+dx,y+dy),"✦",fill=(255,255,255),font=font(28))
        d.text((w/2, h*0.9), label, fill=(255,255,255), font=font(44), anchor="mm", stroke_width=8, stroke_fill=(0,0,0))
    return f
make("lol.gif",(255,205,64),bounce((255,230,120),"","СМЕШНО!"))
make("wow.gif",(124,77,255),bounce((190,170,255),"","ВАУ!"))
make("fire.gif",(255,90,40),bounce((255,180,90),"","ОГОНЬ!"))
def heart(d,t,wh):
    w,h=wh
    s=1+0.12*math.sin(t*math.pi*4); cx,cy=w/2,h*0.46; r=110*s
    d.ellipse([cx-r,cy-r*0.75,cx+r*0.35,cy+r*0.25],fill=(255,80,120)); d.ellipse([cx-r*0.35,cy-r*0.75,cx+r,cy+r*0.25],fill=(255,80,120))
    d.polygon([(cx-r,cy-r*0.1),(cx+r,cy-r*0.1),(cx,cy+r*1.05)],fill=(255,80,120))
    d.text((cx,cy-6),"♥",fill=(255,255,255),font=font(72),anchor="mm")
    d.text((w/2,h*0.86),"ЛЮБОВЬ",fill=(255,255,255),font=font(46),anchor="mm",stroke_width=8,stroke_fill=(120,0,40))
make("love.gif",(255,214,232),heart)
def rocket(d,t,wh):
    w,h=wh
    x=w/2+math.sin(t*math.pi*2)*22; y=h*0.4-abs(math.sin(t*math.pi*2))*60
    d.polygon([(x,y-130),(x-62,y+60),(x+62,y+60)],fill=(240,240,245),outline=(20,20,20))
    d.ellipse([x-26,y-55,x+26,y+5],fill=(80,180,255),outline=(20,20,20),width=4)
    fl=35+28*math.sin(t*math.pi*8); d.polygon([(x-26,y+70),(x+26,y+70),(x,y+70+fl)],fill=(255,150,40))
    for sx,sy in [(60,70),(400,110),(90,330),(390,300)]:
        d.text((sx,sy),"✦",fill=(255,255,255),font=font(30))
    d.text((w/2,h*0.88),"ПОЛЕТЕЛИ!",fill=(255,255,255),font=font(42),anchor="mm",stroke_width=8,stroke_fill=(10,10,60))
make("rocket.gif",(48,52,110),rocket)
def ok(d,t,wh):
    w,h=wh
    y=h*0.42+math.sin(t*math.pi*4)*18
    d.rounded_rectangle([w/2-150,y-85,w/2+150,y+85],radius=42,fill=(64,200,130),outline=(15,60,35),width=6)
    d.text((w/2,y),"👍",font=font(96),anchor="mm")
    d.text((w/2,h*0.78),"ЗАШИБИСЬ",fill=(255,255,255),font=font(44),anchor="mm",stroke_width=8,stroke_fill=(0,60,30))
make("ok.gif",(190,245,215),ok)
