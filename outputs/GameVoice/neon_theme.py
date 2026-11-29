"""Neon 80s Miami look for the player: palette, ttk style and light canvas motion.

Motion stays cheap: the static scene is drawn once per resize and every frame
only moves a few dozen canvas items (~30 fps, paused while minimised), so
capture, OCR and speech keep their time budget. Setting ``animations`` to
false in devices.json draws one still frame instead.
"""
import math
import random
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

NIGHT='#170a2b';PANEL='#221040';FIELD='#2c1550';LINE='#4a2a78';SHADE='#0c0418'
PINK='#ff2e88';HOT='#ff6ec7';CYAN='#2de2f5';ORANGE='#ff8c42';YELLOW='#ffe66d'
TEXT='#f7ecff';MUTED='#b5a0d8';DISABLED='#6f5c92'
GOOD='#3cf2b4';WARN='#ffb84d';BAD='#ff5c7a';INFO=CYAN
FONT='Segoe UI'
SKY=((0,'#0d0221'),(.45,'#3b0a57'),(.78,'#a3245f'),(1,'#ff6b3d'))
GROUND='#130426';PALM='#0b0216'
FRAME_MS=33


def mix(a,b,t):
    """Blend two #rrggbb colours; t=0 gives a, t=1 gives b."""
    t=max(0.,min(1.,t));a=int(a[1:],16);b=int(b[1:],16)
    return '#'+''.join(f'{round(((a>>s)&255)*(1-t)+((b>>s)&255)*t):02x}' for s in (16,8,0))


def gradient(stops,t):
    for (p0,c0),(p1,c1) in zip(stops,stops[1:]):
        if t<=p1:return mix(c0,c1,(t-p0)/(p1-p0) if p1>p0 else 1)
    return stops[-1][1]


def ease_out(t):
    t=max(0.,min(1.,t));return 1-(1-t)**3


def grid_rows(phase,count,horizon,bottom):
    """Floor lines in perspective: dense near the horizon, sliding towards the viewer."""
    return [horizon+(bottom-horizon)*((i+phase%1)/count)**2.2 for i in range(count)]


def sun_gaps(phase,centre,horizon,count=4):
    """(top, bottom) of the sky-coloured slits across the setting sun's lower half."""
    span=horizon-centre;gaps=[]
    for i in range(count):
        z=(i+phase%1)/count;y=centre+span*z;thick=1+span*.11*z
        gaps.append((y,min(horizon,y+thick)))
    return gaps


def motion_enabled():
    try:
        from device_settings import settings
        return bool(settings().get('animations',True))
    except Exception:return True


def font(*choices,size=11,weight='normal',slant='roman'):
    families=set(tkfont.families())
    family=next((name for name in choices if name in families),FONT)
    return (family,size,weight,slant) if slant!='roman' else (family,size,weight)


def set_icon(root):
    """Neon sunset icon for the title bar and taskbar; every later Toplevel inherits it."""
    try:
        from consumer_setup import asset
        path=asset('icon.ico')
        if path:root.iconbitmap(default=str(path))
    except Exception:pass  # A missing icon never stops the player.


def apply(root):
    """Dark neon ttk theme; safe to call again for every window rebuild."""
    root.configure(bg=NIGHT);set_icon(root)
    style=ttk.Style(root);style.theme_use('clam')
    style.configure('.',background=NIGHT,foreground=TEXT,font=(FONT,11),bordercolor=LINE,
                    lightcolor=NIGHT,darkcolor=NIGHT,troughcolor=PANEL,fieldbackground=FIELD,
                    selectbackground=PINK,selectforeground='white',insertcolor=CYAN,focuscolor=CYAN)
    for kind in ('TFrame','TLabel'):style.configure(kind,background=NIGHT,foreground=TEXT)
    style.configure('Muted.TLabel',foreground=MUTED,font=(FONT,10))
    style.configure('Heading.TLabel',foreground=CYAN,font=font('Bahnschrift SemiBold',size=15))
    style.configure('TButton',background=PANEL,foreground=TEXT,bordercolor=LINE,lightcolor=PANEL,
                    darkcolor=PANEL,padding=(12,6),relief='flat',font=(FONT,11))
    style.map('TButton',background=[('disabled',NIGHT),('pressed',PINK),('active','#3a1766')],
              foreground=[('disabled',DISABLED)],bordercolor=[('disabled',PANEL),('active',HOT),('focus',CYAN)],
              lightcolor=[('active','#3a1766')],darkcolor=[('active','#3a1766')])
    style.configure('Accent.TButton',background=PINK,foreground='white',bordercolor=HOT,
                    lightcolor=PINK,darkcolor=PINK,font=(FONT,11,'bold'))
    style.map('Accent.TButton',background=[('disabled',PANEL),('pressed','#c8126a'),('active',HOT)],
              foreground=[('disabled',DISABLED)],lightcolor=[('active',HOT)],darkcolor=[('active',HOT)])
    style.configure('TCheckbutton',background=NIGHT,foreground=TEXT,indicatorbackground=FIELD,
                    indicatorforeground='white',upperbordercolor=LINE,lowerbordercolor=LINE)
    style.map('TCheckbutton',background=[('active',NIGHT)],foreground=[('disabled',DISABLED)],
              indicatorbackground=[('selected',PINK),('active','#3a1766')])
    style.configure('Live.TCheckbutton',foreground=HOT,font=(FONT,12,'bold'),indicatorsize=18,
                    indicatorbackground=FIELD,upperbordercolor=HOT,lowerbordercolor=HOT)
    style.configure('TCombobox',fieldbackground=FIELD,background=PANEL,foreground=TEXT,arrowcolor=CYAN,
                    bordercolor=LINE,lightcolor=FIELD,darkcolor=FIELD,padding=4)
    style.map('TCombobox',fieldbackground=[('readonly',FIELD),('disabled',NIGHT)],
              foreground=[('readonly',TEXT),('disabled',DISABLED)],selectbackground=[('readonly',FIELD)],
              selectforeground=[('readonly',TEXT)],bordercolor=[('focus',CYAN),('hover',HOT)],
              arrowcolor=[('disabled',DISABLED)])
    style.configure('TEntry',fieldbackground=FIELD,foreground=TEXT,bordercolor=LINE,lightcolor=FIELD,
                    darkcolor=FIELD,insertcolor=CYAN,padding=4)
    style.map('TEntry',bordercolor=[('focus',CYAN)],fieldbackground=[('readonly',PANEL)])
    style.configure('TScrollbar',background=PANEL,troughcolor=NIGHT,arrowcolor=MUTED,bordercolor=NIGHT,
                    lightcolor=PANEL,darkcolor=PANEL)
    style.map('TScrollbar',background=[('active',LINE)])
    style.configure('Horizontal.TProgressbar',background=PINK,troughcolor=PANEL,bordercolor=LINE,
                    lightcolor=HOT,darkcolor=PINK,thickness=10)
    style.configure('Horizontal.TScale',background=PINK,troughcolor=PANEL,bordercolor=LINE,
                    lightcolor=HOT,darkcolor=PINK)
    style.map('Horizontal.TScale',background=[('active',HOT)])
    style.configure('Treeview',background=FIELD,fieldbackground=FIELD,foreground=TEXT,bordercolor=LINE,rowheight=24)
    style.map('Treeview',background=[('selected',PINK)],foreground=[('selected','white')])
    style.configure('Treeview.Heading',background=PANEL,foreground=CYAN,bordercolor=LINE,relief='flat')
    style.map('Treeview.Heading',background=[('active','#3a1766')])
    for option,value in (('background',FIELD),('foreground',TEXT),('selectBackground',PINK),
                         ('selectForeground','white'),('font',(FONT,11))):
        root.option_add('*TCombobox*Listbox.'+option,value)
    return style


def text_box(master,**options):
    """tk.Text in the theme: dark panel, neon focus edge."""
    settings=dict(bg=PANEL,fg=TEXT,insertbackground=CYAN,selectbackground=PINK,relief='flat',
                  highlightthickness=1,highlightbackground=LINE,highlightcolor=PINK,padx=10,pady=8)
    settings.update(options);return tk.Text(master,**settings)


def after_safe(widget,ms,callback):
    try:return widget.after(ms,callback)
    except tk.TclError:return None


def fade_in(window,ms=280):
    """Window opens with a short fade; always ends fully opaque."""
    def opaque():
        try:window.attributes('-alpha',1.0)
        except tk.TclError:pass
    if not motion_enabled():opaque();return
    try:window.attributes('-alpha',0.0)
    except tk.TclError:return
    start=time.perf_counter()
    def step():
        t=(time.perf_counter()-start)*1000/ms
        try:window.attributes('-alpha',ease_out(t))
        except tk.TclError:return
        if t<1:after_safe(window,16,step)
        else:opaque()
    after_safe(window,16,step);after_safe(window,ms+1500,opaque)


def slide_in(canvas,item,direction=1,ms=260):
    """Wizard page enters from the side it is moving towards."""
    distance=max(80,canvas.winfo_width()*.3)*direction
    if not motion_enabled() or not direction:canvas.coords(item,0,0);return
    start=time.perf_counter()
    def step():
        t=(time.perf_counter()-start)*1000/ms
        try:canvas.coords(item,distance*(1-ease_out(t)),0)
        except tk.TclError:return
        if t<1:after_safe(canvas,15,step)
    step()


def flash(text,tag,start=HOT,end=TEXT,ms=900):
    """A freshly recognised line glows pink, then settles to normal text."""
    if not motion_enabled():return
    begun=time.perf_counter()
    def step():
        t=(time.perf_counter()-begun)*1000/ms
        try:
            if t>=1:text.tag_delete(tag);return
            text.tag_configure(tag,foreground=mix(start,end,ease_out(t)))
        except tk.TclError:return
        after_safe(text,40,step)
    try:text.tag_configure(tag,foreground=start)
    except tk.TclError:return
    after_safe(text,40,step)


class NeonHeader(tk.Canvas):
    """Sunset banner: striped sun, moving floor grid, swaying palms, neon title."""

    def __init__(self,master,title='GameVoice',subtitle='',height=132,sign=True):
        super().__init__(master,height=height,bg=SHADE,highlightthickness=0,bd=0)
        self.title,self.subtitle,self.show_sign=title,subtitle,sign
        self.motion=motion_enabled();self.live=False;self.steps=None
        self.started=time.perf_counter();self.job=None;self.rebuild_job=None;self.built_width=0
        self.flicker_at=self.started+random.uniform(2,5);self.flicker=()
        self.rng=random.Random(7)
        self.title_font=font('Segoe Script',size=max(20,round(height*.23)),weight='bold')
        self.subtitle_font=font('Bahnschrift SemiBold','Segoe UI Semibold',size=max(9,round(height*.08)))
        self.sign_font=font('Bahnschrift SemiBold','Segoe UI Semibold',size=10)
        self.bind('<Configure>',self.schedule_rebuild)
        self.bind('<Destroy>',lambda _:self.stop())

    # --- public API ---------------------------------------------------
    def set_live(self,live):
        self.live=bool(live);self.draw_sign(time.perf_counter())

    def set_motion(self,enabled):
        self.motion=bool(enabled)
        if self.motion and self.job is None:self.tick()
        elif not self.motion and getattr(self,'sign',None):
            now=time.perf_counter();self.frame(now);self.draw_sign(now);self.draw_steps(now)
            self.itemconfigure(self.title_item,fill=PINK)

    def set_step(self,current,total):
        self.steps=(current,total,time.perf_counter());self.draw_steps(time.perf_counter())

    def stop(self):
        for job in (self.job,self.rebuild_job):
            if job:
                try:self.after_cancel(job)
                except tk.TclError:pass
        self.job=self.rebuild_job=None

    # --- scene --------------------------------------------------------
    def schedule_rebuild(self,event):
        if abs(event.width-self.built_width)<2:return
        if self.rebuild_job:self.after_cancel(self.rebuild_job)
        self.rebuild_job=self.after(40 if self.built_width else 1,self.build)

    def build(self):
        self.rebuild_job=None
        w=max(200,self.winfo_width());h=int(self.cget('height'));self.built_width=w
        self.delete('all');self.w,self.h=w,h;self.horizon=hz=round(h*.7)
        # Sky bands.
        for y in range(0,hz,3):
            self.create_rectangle(0,y,w,y+3,fill=gradient(SKY,y/hz),width=0)
        self.stars=[]
        for _ in range(22):
            x=self.rng.uniform(0,w);y=self.rng.uniform(4,hz*.55);size=self.rng.choice((1,1,2))
            self.stars.append(self.create_rectangle(x,y,x+size,y+size,fill='#d9c6ff',width=0))
        # Setting sun: gradient rows, lower half sliced by moving gaps.
        self.sun_x=sx=w*.66;self.sun_r=r=h*.36;self.sun_y=cy=hz-r*.6
        for y in range(round(cy-r),hz):
            half=math.sqrt(max(0,r*r-(y-cy)**2))
            self.create_line(sx-half,y,sx+half,y,fill=mix(YELLOW,PINK,(y-(cy-r))/(hz-(cy-r))))
        self.gaps=[self.create_rectangle(0,0,0,0,width=0) for _ in range(5)]
        # Floor.
        self.create_rectangle(0,hz,w,h,fill=GROUND,width=0)
        for i in range(-9,10):
            self.create_line(sx+i*w*.012,hz,sx+i*w*.16,h,fill='#5a1670')
        self.rows=[self.create_line(0,0,0,0) for _ in range(7)]
        self.create_line(0,hz,w,hz,fill=HOT,width=2)
        # Palms stand on the horizon; fronds are redrawn for a slow sway.
        self.palms=[]
        for x,scale,lean in ((w*.53,.55,-.10),(w*.86,.74,.16),(w*.95,.6,-.06)):
            self.palms.append(self.make_palm(x,hz+2,h*scale,lean))
        # Title: cyan offset shadow + pink core, like a neon tube.
        tx,ty=22,round(h*.36)
        self.create_text(tx+3,ty+3,text=self.title,anchor='w',font=self.title_font,fill='#0a8ea0')
        self.title_item=self.create_text(tx,ty,text=self.title,anchor='w',font=self.title_font,fill=PINK)
        if self.subtitle:
            spaced=' '.join(self.subtitle.upper())
            self.create_text(tx+3,ty+round(h*.27)+1,text=spaced,anchor='w',font=self.subtitle_font,fill=SHADE)
            self.create_text(tx+2,ty+round(h*.27),text=spaced,anchor='w',font=self.subtitle_font,fill=CYAN)
        # Created even when hidden: steps and tests use it as the 'scene built' marker.
        self.sign=[self.create_polygon(0,0,0,0,smooth=True,width=2,fill=SHADE,state='normal' if self.show_sign else 'hidden'),
                   self.create_text(0,0,anchor='center',font=self.sign_font,state='normal' if self.show_sign else 'hidden')]
        self.step_items=[]
        now=time.perf_counter();self.frame(now);self.draw_sign(now);self.draw_steps(now)
        if self.job is None:self.job=self.after(FRAME_MS,self.tick)

    def make_palm(self,x,base,height,lean):
        top=(x+height*lean,base-height)
        trunk=self.create_line(x,base,x+height*lean*.35,base-height*.55,*top,smooth=True,
                               width=max(3,round(height*.06)),fill=PALM,capstyle='round')
        fronds=[self.create_line(0,0,0,0,smooth=True,width=max(3,round(height*.065)),fill=PALM,capstyle='round')
                for _ in range(10)]
        return {'top':top,'size':height*.5,'fronds':fronds,'trunk':trunk,'phase':x*.013}

    def frame(self,now):
        t=now-self.started if self.motion else 0
        hz,h,w=self.horizon,self.h,self.w
        for item,y in zip(self.rows,grid_rows(t*.45,len(self.rows),hz,h+6)):
            self.coords(item,0,y,w,y);self.itemconfigure(item,fill=mix(GROUND,PINK,.25+.75*(y-hz)/(h-hz)))
        sx,r,cy=self.sun_x,self.sun_r,self.sun_y
        for item,(top,bottom) in zip(self.gaps,sun_gaps(t*.35,cy-r*.15,hz,5)):
            half=math.sqrt(max(0,r*r-(top-cy)**2))+2
            self.coords(item,sx-half,top,sx+half,bottom);self.itemconfigure(item,fill=gradient(SKY,top/hz))
        for palm in self.palms:
            (px,py),size=palm['top'],palm['size'];sway=math.sin(t*1.4+palm['phase'])*.06
            for i,item in enumerate(palm['fronds']):
                angle=math.pi*(-.08+i/9*1.16)+sway;side=math.cos(angle)
                mid=(px+side*size*.55,py-math.sin(angle)*size*.32-size*.12)
                tip=(px+side*size,py-math.sin(angle)*size*.2+size*.28)
                self.coords(item,px,py,*mid,*tip)
        if self.motion:
            star=self.stars[int(t*9)%len(self.stars)]
            self.itemconfigure(star,fill=self.rng.choice(('#d9c6ff','#6b4d9a','#ffffff',CYAN)))
            if now>=self.flicker_at:
                self.flicker=(now,);self.flicker_at=now+random.uniform(4,10)
            dim=bool(self.flicker) and int((now-self.flicker[0])*1000/55) in (0,1,3)
            if self.flicker and now-self.flicker[0]>.25:self.flicker=()
            self.itemconfigure(self.title_item,fill='#7a2350' if dim else PINK)

    def draw_sign(self,now):
        if not getattr(self,'sign',None) or not self.show_sign:return
        text='●  В ЭФИРЕ' if self.live else 'ОЗВУЧКА ВЫКЛ.'
        width=tkfont.Font(font=self.sign_font).measure(text)+28;x1=self.w-14;x0=x1-width;y0=12;y1=y0+28
        self.coords(self.sign[0],x0+8,y0,x1-8,y0,x1,y0,x1,y0+8,x1,y1-8,x1,y1,x1-8,y1,x0+8,y1,x0,y1,x0,y1-8,x0,y0+8,x0,y0)
        self.coords(self.sign[1],(x0+x1)/2,(y0+y1)/2)
        if self.live:
            glow=(math.sin((now-self.started)*5)+1)/2 if self.motion else 1
            colour=mix(PINK,'#ffd1ea',glow*.6)
        else:colour='#7d6a9e'
        self.itemconfigure(self.sign[0],outline=colour);self.itemconfigure(self.sign[1],text=text,fill=colour)

    def draw_steps(self,now):
        if not self.steps or not getattr(self,'sign',None):return
        current,total,since=self.steps
        if len(self.step_items)!=total:
            for item in self.step_items:self.delete(item)
            self.step_items=[(self.create_rectangle(0,0,0,0,width=1),self.create_rectangle(0,0,0,0,width=0)) for _ in range(total)]
        x,y=24,self.h-14;size=54
        for i,(edge,fill) in enumerate(self.step_items):
            x0=x+i*(size+8);self.coords(edge,x0,y,x0+size,y+5)
            if i<current:self.itemconfigure(edge,outline=CYAN);self.coords(fill,x0,y,x0+size,y+5);self.itemconfigure(fill,fill=CYAN)
            elif i==current:
                grow=ease_out((now-since)/.45) if self.motion else 1
                self.itemconfigure(edge,outline=HOT);self.coords(fill,x0,y,x0+size*grow,y+5);self.itemconfigure(fill,fill=PINK)
            else:self.itemconfigure(edge,outline=LINE);self.coords(fill,0,0,0,0)

    def tick(self):
        self.job=None
        if not self.motion:return
        try:
            if not self.winfo_viewable() or self.winfo_toplevel().state()=='iconic':
                self.job=self.after(400,self.tick);return
            now=time.perf_counter();self.frame(now);self.draw_sign(now);self.draw_steps(now)
            self.job=self.after(FRAME_MS,self.tick)
        except tk.TclError:self.job=None
