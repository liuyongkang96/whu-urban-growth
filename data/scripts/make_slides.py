"""Build A's editable three-slide presentation from the real derived data."""
import csv
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches, Pt

DATA = Path(__file__).resolve().parents[1]
NAVY = '152F40'
WHITE = 'FFFFFF'
TEAL = '008A83'
MUTED = '536B78'
BG = 'F4F7F8'
prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)


def rect(slide, x, y, w, h, color):
    s = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    s.fill.solid()
    s.fill.fore_color.rgb = RGBColor.from_string(color)
    s.line.fill.background()
    return s


def text(slide, x, y, w, h, content, size=22, color=NAVY, bold=False):
    s = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = s.text_frame
    frame.word_wrap = True
    for i, line in enumerate(content.split('\n')):
        p = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
        p.text = line
        p.font.name = 'Microsoft YaHei'
        p.font.size = Pt(size)
        p.font.bold = bold
        p.font.color.rgb = RGBColor.from_string(color)
        p.space_after = Pt(12)
    return s


def slide(number, title):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    s.background.fill.solid()
    s.background.fill.fore_color.rgb = RGBColor.from_string(BG)
    rect(s, .45, .55, .1, .56, TEAL)
    text(s, .75, .48, 12, .8, title, 29, bold=True)
    text(s, .65, 7.02, 11.8, .3, '武汉中心城区样区  |  数据 © DLR，WSF Evolution，CC BY 4.0', 11, MUTED)
    text(s, 12.2, 6.95, .6, .4, f'{number:02}', 14, TEAL)
    return s


s = slide(1, '给你 2010 年地图，能找到随后五年增长最快的十格吗？')
text(s, .85, 1.65, 11.8, 1.1, '从历史像元，到五年增长热点', 40, bold=True)
for x, year, label in [(1.0, '2010', '停在截止年\n只使用历史输入'), (5.0, '预测', '每个 1 km² 网格\n估计未来新增面积'), (9.0, '2015', '揭晓遥感记录\n检验误差与 Top10')]:
    rect(s, x-.1, 3.15, 3.5, 2.25, WHITE)
    text(s, x+.15, 3.37, 3.0, .7, year, 36, TEAL, True)
    text(s, x+.15, 4.25, 3.0, 1.0, label, 20)
text(s, 1, 5.9, 11.5, .7, '历史回测：评估同一遥感产品中的增长模式。', 22, MUTED)
s.notes_slide.notes_text_frame.text = '约30秒。我们把地图停在2010年，给每个一平方千米网格估计未来五年的新增聚居地面积，随后揭晓遥感记录，看模型找到哪些热点、错过哪里。这里做的是固定样区的历史回测。'

with (DATA/'derived/features.csv').open(encoding='utf-8', newline='') as stream:
    rows = [r for r in csv.DictReader(stream) if r['t'] == '2010']
cells = [(tuple(map(int, r['grid_id'].split('_'))), float(r['cover'])) for r in rows]
s = slide(2, f'统一面积口径：{len(rows):,} 个完整网格')
minc, maxc = min(c[0][0] for c in cells), max(c[0][0] for c in cells)
minr, maxr = min(c[0][1] for c in cells), max(c[0][1] for c in cells)
scale = min(5.3/(maxc-minc+1), 4.4/(maxr-minr+1))
colors = ['E0ECEB', 'A1CEBD', '4FAD94', '00786E']
for (col, row), cover in cells:
    color = colors[0 if cover < .1 else 1 if cover < .3 else 2 if cover < .6 else 3]
    rect(s, .95+(col-minc)*scale, 1.7+(maxr-row)*scale, scale*.97, scale*.97, color)
text(s, .95, 6.35, 5.8, .4, '真实网格｜2010 年已识别面积占整格比例', 14, MUTED)
for i, label in enumerate(['<10%', '10–30%', '30–60%', '≥60%']):
    rect(s, .95+i*1.35, 6.02, .2, .18, colors[i])
    text(s, 1.2+i*1.35, 5.93, 1.1, .35, label, 11)
text(s, 7, 1.8, 5.35, 4.3,
     'DLR WSF Evolution\n1985 为基期，后续值为首次识别年份\n0 不计入已识别面积\nEPSG:6933 等面积投影\n25 m 计算像元 × 40×40 = 1 km²', 24)
text(s, 7, 6.0, 5.35, .8, '114.10–114.60°E  /  30.35–30.75°N\n25 m 是计算尺度，原产品约 30 m。', 15, MUTED)
s.notes_slide.notes_text_frame.text = '约40秒。每个有效像元记录首次识别年份，1985为基期。样区转到等面积投影后只保留完整的2021个网格。每格1600个25米计算像元。图中是2010年已识别面积占比；0不进入识别面积，但分母始终是整格。源文件完整读取并留存SHA-256。'

s = slide(3, '从 40 个新增像元，得到 0.025 km² 标签')
palette = ['456F88']*100 + ['65A99B']*20 + ['DCA756']*30 + ['E66448']*40 + ['E6ECEF']*(1600-190)
for i, color in enumerate(palette):
    r, c = divmod(i, 40)
    rect(s, .95+c*.105, 1.65+r*.105, .098, .098, color)
text(s, .95, 6.05, 4.6, .6, '手算示例（fixture）｜40×40 像元', 16, MUTED)
text(s, 6.0, 1.65, 6.3, .7, 't = 2010，未来区间 (2010, 2015]', 26, bold=True)
text(s, 6.0, 2.65, 6.3, .8, '40 × 0.000625 = 0.025 km²', 30, TEAL, True)
text(s, 6.0, 3.55, 6.3, 2.1,
     '过去五年：30 像元 → 0.01875 km²\n截至 2010：150 / 1600 = 0.09375\n四个截止年，共 8,084 行特征\n保留零增长格，输入仅使用截止年以前信息', 21)
text(s, 6.0, 6.05, 6.3, .65, '程序核验通过；QGIS 三格人工核验待完成。', 17, MUTED)
for i, (label, color) in enumerate([('1985', '456F88'), ('2005', '65A99B'), ('2010', 'DCA756'), ('2015', 'E66448')]):
    rect(s, .95+i*1.1, 6.62, .16, .16, color)
    text(s, 1.15+i*1.1, 6.52, .9, .35, label, 11)
s.notes_slide.notes_text_frame.text = '约50秒。每像元25乘25米，即0.000625平方千米。手算格中2011到2015年的40个新增像元对应0.025平方千米。区间左开右闭，2010不能计入未来。历史输入是识别面积占比、过去五年增长、邻格占比和最近识别像元距离。训练1995和2000，验证2005，测试2010；零增长格保留。程序核验通过，QGIS人工核验仍待完成。'
prs.save(DATA/'A_数据与方法.pptx')
print(f'Created 3 slides: {DATA / "A_数据与方法.pptx"}')
