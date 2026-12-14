from theme import palette, stylesheet

def contrast(a,b):
    def luminance(hex_color):
        rgb = [int(hex_color[i:i+2],16)/255 for i in (1,3,5)]
        return sum(weight*(v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4)
                   for weight,v in zip([.2126,.7152,.0722],rgb))
    x,y = sorted([luminance(a),luminance(b)])
    return (y+.05)/(x+.05)

def test_palette_switch_preserves_contrast():
    for light in (False, True):
        colors=palette(light)
        qss=stylesheet(colors)
        assert '$' not in qss
        assert colors['base'] in qss
        for text,background in [('text','base'),('muted','base'),('caption','surface'),
                                ('selectedText','selected'),('onPrimary','primary'),
                                ('dangerText','danger'),('mapLabel','water')]:
            assert contrast(colors[text],colors[background])>=4.5
        for line in ('series','reference'):
            assert contrast(colors[line],colors['surface'])>=3
