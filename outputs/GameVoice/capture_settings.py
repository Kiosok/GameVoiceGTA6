"""DirectShow discovery and validated capture settings for the public app."""
import re
import subprocess
from device_settings import settings
from gamevoice import ffmpeg_path, HIDDEN

DEFAULT_MODE = {'width':1280, 'height':720, 'fps':30, 'codec':'mjpeg'}


def parse_devices(text):
    return list(dict.fromkeys(re.findall(r'"([^"\r\n]+)" \(video\)', text)))


def parse_modes(text):
    modes = []
    for line in text.splitlines():
        codec = re.search(r'(vcodec|pixel_format)=(\w+)', line)
        if not codec or codec[2] not in ('mjpeg','yuyv422','uyvy422','nv12'):continue
        for width,height,fps in re.findall(r's=(\d+)x(\d+) fps=([\d.]+)',line):
            mode = {'width':int(width),'height':int(height),'fps':min(30,float(fps)),
                    'codec':codec[2]}
            if valid_mode(mode) and mode not in modes:modes.append(mode)
    return sorted(modes,key=lambda m:(m['width']!=1280 or m['height']!=720,
        m['fps']<29, m['codec']!='mjpeg',abs(m['width']*m['height']-1280*720)))


def valid_mode(mode):
    try:
        return (isinstance(mode,dict) and type(mode['width']) is int and
            type(mode['height']) is int and 160<=mode['width']<=4096 and
            120<=mode['height']<=2160 and 1<=float(mode['fps'])<=60 and
            mode['codec'] in ('mjpeg','yuyv422','uyvy422','nv12'))
    except (KeyError,ValueError,TypeError):return False


def query(arguments):
    result = subprocess.run([ffmpeg_path(),'-hide_banner',*arguments],
        capture_output=True,creationflags=HIDDEN,timeout=15)
    return result.stderr.decode('utf8','replace')


def devices():
    return parse_devices(query(['-list_devices','true','-f','dshow','-i','dummy']))


def modes(device):
    return parse_modes(query(['-list_options','true','-f','dshow','-i','video='+device]))


def mode_label(mode):
    return f"{mode['width']}×{mode['height']} · {float(mode['fps']):g} кадр/с · {mode['codec']}"


def capture_command():
    config=settings()
    device=config.get('capture_device','USB3.0 Video')
    if not isinstance(device,str) or not device.strip() or any(c in device for c in '\r\n\0'):
        raise ValueError('Выберите карту захвата в настройках.')
    mode=config.get('capture_mode',DEFAULT_MODE)
    if not valid_mode(mode):raise ValueError('Выберите поддерживаемый режим карты захвата.')
    command=[ffmpeg_path(),'-hide_banner','-loglevel','warning','-rtbufsize','16M',
        '-f','dshow','-video_size',f"{mode['width']}x{mode['height']}",
        '-framerate',f"{float(mode['fps']):g}"]
    command+=['-vcodec','mjpeg'] if mode['codec']=='mjpeg' else ['-pixel_format',mode['codec']]
    command+=['-i','video='+device,'-an']
    if mode['codec']=='mjpeg' and (mode['width'],mode['height'])==(1280,720):
        command+=['-c:v','copy']
    else:
        command+=['-vf','scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2',
                  '-c:v','mjpeg','-q:v','3','-threads','2']
    return command+['-f','image2pipe','pipe:1']
