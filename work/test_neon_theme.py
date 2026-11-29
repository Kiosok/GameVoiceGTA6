"""Neon look: colour maths, motion geometry and the animation switch."""
from pathlib import Path
import sys
import tkinter as tk
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs/GameVoice'))
import neon_theme as neon
from device_settings import write_settings


class NeonThemeTests(unittest.TestCase):
    def test_colour_mix_and_gradient_ends(self):
        self.assertEqual(neon.mix('#000000','#ffffff',0),'#000000')
        self.assertEqual(neon.mix('#000000','#ffffff',1),'#ffffff')
        self.assertEqual(neon.mix('#000000','#ffffff',.5),'#808080')
        self.assertEqual(neon.mix('#000000','#ffffff',7),'#ffffff')
        self.assertEqual(neon.gradient(neon.SKY,0),neon.SKY[0][1])
        self.assertEqual(neon.gradient(neon.SKY,1),neon.SKY[-1][1])

    def test_floor_lines_stay_below_horizon_and_crowd_towards_it(self):
        for phase in (0,.3,.99,5.5):
            rows=neon.grid_rows(phase,7,90,132)
            self.assertEqual(rows,sorted(rows))
            self.assertTrue(all(90<=y<=132 for y in rows))
        rows=neon.grid_rows(0,7,90,132)
        self.assertLess(rows[1]-rows[0],rows[-1]-rows[-2])

    def test_sun_gaps_cover_only_the_lower_half(self):
        for phase in (0,.5,.9):
            for top,bottom in neon.sun_gaps(phase,60,90,5):
                self.assertTrue(60<=top<=bottom<=90)

    def test_animation_switch_is_read_from_settings(self):
        write_settings({})
        self.assertTrue(neon.motion_enabled())
        write_settings({'animations':False})
        self.assertFalse(neon.motion_enabled())
        write_settings({})

    def test_icon_has_every_windows_size_and_round_corners(self):
        from PIL import Image
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
        import render_icon
        from consumer_setup import asset
        with Image.open(asset('icon.ico')) as icon:
            self.assertTrue({(16,16),(32,32),(48,48),(256,256)}<=set(icon.info['sizes']))
        for size in (16,48):
            image=render_icon.draw(size)
            self.assertEqual((image.size,image.mode),((size,size),'RGBA'))
            self.assertEqual(image.getpixel((0,0))[3],0)
            self.assertEqual(image.getpixel((size//2,size//2))[3],255)

    def test_header_draws_and_stops_with_its_window(self):
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest('No display: '+str(exc))
        try:
            root.withdraw();neon.apply(root)
            header=neon.NeonHeader(root,'GameVoice','Проверка',height=120)
            header.pack(fill='x');root.geometry('640x200');root.update()
            header.build();header.set_live(True);header.set_step(1,3);header.frame(header.started+2.5)
            self.assertEqual(len(header.step_items),3)
            self.assertIn('ЭФИР',header.itemcget(header.sign[1],'text'))
            header.set_motion(False);header.set_live(False)
            self.assertIn('ВЫКЛ',header.itemcget(header.sign[1],'text'))
            header.destroy();root.update()
            self.assertIsNone(header.job)
        finally:root.destroy()


if __name__=='__main__':unittest.main()
