"""Single-page, vector A4 snapshot of an AquaSim Studio run."""
from datetime import datetime
from math import cos, sin

from PySide6.QtCore import QMarginsF, QPointF, QRectF, Qt, QSaveFile, QIODevice
from PySide6.QtGui import QColor, QFont, QPageSize, QPainter, QPdfWriter, QPen, QPolygonF

from simulation import MODES, score
from translations import Translator


def write_pdf(frame: dict, path: str, language='tr'):
    t = Translator(language)
    # Keep the previous report intact if a write fails.
    output = QSaveFile(str(path))
    if not output.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError(output.errorString())
    doc = QPdfWriter(output)
    doc.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    doc.setPageMargins(QMarginsF(0, 0, 0, 0))
    doc.setResolution(144)
    doc.setTitle('AquaSim Studio • ' + t('Görev performans raporu'))
    doc.setCreator('AquaSim Studio')
    p = QPainter(doc)
    if not p.isActive():
        raise OSError('PDF oluşturulamadı')
    try:
        p.scale(doc.width() / 1190, doc.height() / 1684)
        _page(p, frame, t)
    finally:
        p.end()
    del doc
    if not output.commit():
        raise OSError(output.errorString())


def _page(p, s, t):
    c = s['cfg']
    navy, ink, gray = '#09283d', '#14334b', '#496478'
    aqua, teal, amber, pale = '#6df1da', '#047865', '#a7490a', '#edf4f7'
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    def rect(x, y, w, h, color):
        p.fillRect(QRectF(x, y, w, h), QColor(color))

    def label(x, y, value, size=22, color=ink, bold=False, width=1045, right=False):
        font = QFont('Arial')
        font.setPixelSize(size)
        font.setBold(bold)
        p.setFont(font)
        p.setPen(QColor(color))
        flags = Qt.AlignmentFlag.AlignVCenter | (Qt.AlignmentFlag.AlignRight if right else Qt.AlignmentFlag.AlignLeft)
        value = p.fontMetrics().elidedText(t(str(value)), Qt.TextElideMode.ElideRight, width)
        p.drawText(QRectF(x, y, width, size * 1.48), flags, value)

    def num(v, n=1):
        value = f'{v:.{n}f}'
        return value.replace('.', ',') if t.language=='tr' else value

    rect(0, 0, 1190, 1684, "#ffffff")
    rect(0, 0, 1190, 238, navy)
    rect(0, 0, 1190, 10, aqua)
    label(72, 42, 'AQUASIM   /   STUDIO', 24, aqua, True)
    label(72, 42, datetime.now().strftime('%d.%m.%Y   %H.%M'), 22, '#e2eff5', right=True)
    label(72, 84, 'Görev performans raporu', 49, '#ffffff', True)
    mode = MODES.get(s['mode'], s['mode'])
    label(72, 171, f"{t(mode)}    /    {t(s['status'])}    /    {t('Tohum')} {c['seed']}", 24, '#d0e1eb')

    items = [('Mesafe', num(s['distance']) + ' m'), ('Enerji', num(s['wh'], 2) + ' Wh'),
             ('Kalan batarya', t.percent(num(s['battery']))), ('Toplanan atık', f"{s['count']} {t('adet')}")]
    for i, (title, value) in enumerate(items):
        x = 72 + i*265
        rect(x, 278, 250, 114, pale)
        label(x+19, 291, title, 21, gray)
        label(x+19, 325, value, 32, navy, True, 222)

    label(72, 434, 'Başarı ölçütleri', 32, navy, True)
    for x, title in [(72, 'ÖLÇÜT'), (428, 'ÖLÇÜM'), (632, 'HEDEF'), (868, 'SONUÇ')]:
        label(x, 502, title, 19, gray, True, 230)
    for i, (name, value, goal, unit) in enumerate(score(s)):
        y = 548+i*60
        rect(72, y-6, 1045, 2, '#d9e6ee')
        passed = value is not None and value >= goal
        color = gray if value is None else teal if passed else amber
        if i == 0 and s['mode'] in ('lawn', 'waste'):
            name = 'Görev hedefleri'
        label(72, y+5, name, width=346)
        measure = '—' if value is None else (t.percent(num(value)) if unit == '%' else num(value)+' '+t('dk'))
        label(428, y+5, measure, 22, ink, True, 192)
        label(632, y+5, t.percent(str(goal)) if unit == '%' else str(goal)+' '+t('dk'), width=175)
        label(868, y+5, 'Veri yok' if value is None else 'Sağlandı' if passed else 'Hedefin altında',
              22, color, True, 244)
    label(72, 868, f"{t('Hazne')}   {num(s['kg'], 3)} / {num(c['capacity'])} kg       {t('Çarpışma')}   {s['collisions']}       "
          f"{t('Anlık güç')}   {num(s['power'])} W", 22, gray)
    rect(72, 933, 1045, 2, '#c9dde7')
    label(72, 964, 'Görev alanı', 30, navy, True)
    label(630, 964, 'Deney koşulları', 30, navy, True)

    # North-up in local metres. The route is the remaining plan, not a track log.
    p.save()
    p.translate(330, 1202)
    p.scale(8.6, -8.6)
    rect(-30, -20, 60, 40, navy)
    p.setClipRect(QRectF(-30, -20, 60, 40))
    for x in range(-25, 30, 5):
        rect(x, -20, .085, 40, '#214960')
    for y in range(-15, 20, 5):
        rect(-30, y, 60, .085, '#214960')
    p.setPen(Qt.PenStyle.NoPen)
    for objects, color in ((s['obstacles'], '#f98865'), (s['trash'], '#ffdb76')):
        p.setBrush(QColor(color))
        for o in objects:
            r = o.get('r', .32)
            p.drawEllipse(QPointF(o['x'], o['y']), r, r)
    p.setPen(QPen(QColor(aqua), .21, Qt.PenStyle.DashLine))
    p.drawPolyline(QPolygonF([QPointF(s['x'], s['y'])] + [QPointF(x, y) for x, y in s['route']]))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor('white'))
    dx, dy = cos(s['yaw']), sin(s['yaw'])
    p.drawPolygon(QPolygonF([QPointF(s['x']+dx*u-dy*v, s['y']+dy*u+dx*v)
                              for u,v in [(1.8, 0), (-1.4, 1.1), (-.7, 0), (-1.4, -1.1)]]))
    p.restore()
    label(72, 1394, '60 × 40 m   /   Kuzey yukarı   /   Kare 5 m', 20, gray)
    for i, (color, name) in enumerate([('#e4532b','Engel'),('#ecab05','Atık'),(teal,'Kalan rota')]):
        rect(72+152*i, 1445, 15, 15, color)
        label(94+152*i, 1438, name, 20, gray, width=133)

    env = {'pool':'Havuz','lake':'Göl','river':'Nehir'}[c['environment']]
    vis = {'day':'Gündüz','night':'Gece','fog':'Sis'}[c['visibility']]
    source = {'waiting':'Beklemede','geometric':'Geometrik','opencv':'OpenCV'}.get(s['sensor']['camera_source'], '—')
    conditions = [
        ('Model', 'Kinematik' if c['model']=='kinematic' else 'Dinamik'),
        ('Ortam', f'{t(env)} / {t(vis)}'),
        ('Dalga', ['Sakin','Orta','Dalgalı'][c['wave']]),
        ('Akıntı', f"{num(c['current'],2)} m/s · {num(c['current_dir'],0)}°"),
        ('Rüzgâr', f"{num(c['wind'])} m/s · {num(c['wind_dir'],0)}°"),
        ('Kamera', source),
        ('Batarya', f"{num(c['voltage'])} V · {num(c['ah'])} Ah"),
        ('Motor enerjisi', f"{num(s['wh_parts']['motors'],2)} Wh"),
        ('Konveyör enerjisi', f"{num(s['wh_parts']['belt'],2)} Wh"),
        ('Elektronik enerjisi', f"{num(s['wh_parts']['electronics'],2)} Wh"),
    ]
    for i, (title, value) in enumerate(conditions):
        label(630, 1030+45*i, title, 21, gray, width=220)
        label(851, 1030+45*i, value, 21, ink, True, 266, True)
    rect(72, 1511, 1045, 2, '#c9dde7')
    label(72, 1540, 'SİMÜLASYON VERİSİ', 20, teal, True)
    label(72, 1575, 'Bu ölçümler sanal görevden alınmıştır. Gerçek araçta deneysel doğrulama gerekir.', 21, gray)
    label(72, 1610, 'Süre, rapor anına kadar geçen simülasyon zamanıdır. Yönler doğudan saat yönünün tersine ölçülür.', 19, gray)
