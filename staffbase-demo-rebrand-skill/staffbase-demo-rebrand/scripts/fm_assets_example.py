"""EXAMPLE (customer-specific): copy and edit the palette, text and logo paths. NewCo Security File Manager assets (PIL + ffmpeg). Output: <scratchpad>/newco-fm/{campaign,brandkit,pdfs,video,logos,illustrations,comms,icons}.
Palette from the live theme (navy #005789, blue #008ccc, deep navy #10253f, link blue #0073a8, orange #e06c2a).
Fonts: DIN Condensed Bold (headline stand-in for the licensed condensed face / Oswald) and Avenir Next (body stand-in for Montserrat); both ship with macOS."""
import os, shutil, subprocess, sys, glob
from PIL import Image, ImageDraw, ImageFont

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser('~/demo-mocks/NewCoSecurity/_assets/fm')
ASSETS = os.path.expanduser('~/demo-mocks/NewCoSecurity/_assets/')
F = '/System/Library/Fonts/'
HEAD = lambda s: ImageFont.truetype(F + 'Supplemental/DIN Condensed Bold.ttf', s)
BODY = lambda s: ImageFont.truetype(F + 'Avenir Next.ttc', s, index=7)
BOLD = lambda s: ImageFont.truetype(F + 'Avenir Next.ttc', s, index=2)
NAVY = (0, 87, 137); BLUE = (0, 140, 204); DEEP = (16, 37, 63); LINK = (0, 115, 168); ORANGE = (224, 108, 42)
AIR = (237, 244, 248); SLATE = (215, 222, 228); WHITE = (255, 255, 255); CHAR = (40, 44, 52); MUTE = (90, 105, 125); ICE = (190, 222, 240)
LOGO_C = Image.open(ASSETS + 'out/logo-primary.png').convert('RGBA'); LOGO_W = Image.open(ASSETS + 'out/logo-white.png').convert('RGBA')
LOGO_C = LOGO_C.resize((1800, round(1800 * LOGO_C.height / LOGO_C.width)), Image.LANCZOS)
LOGO_W = LOGO_W.resize((1800, round(1800 * LOGO_W.height / LOGO_W.width)), Image.LANCZOS)


def logo(im, x, y, h, white=False):
    l = LOGO_W if white else LOGO_C; w = int(l.width * h / l.height); l2 = l.resize((w, h), Image.LANCZOS); im.paste(l2, (x, y), l2); return w


def wrap(d, text, fnt, maxw):
    out = []; cur = ''
    for w in text.split():
        t = (cur + ' ' + w).strip()
        if d.textlength(t, font=fnt) <= maxw: cur = t
        else: out.append(cur); cur = w
    if cur: out.append(cur)
    return out


def block(d, x, y, text, fnt, fill, maxw, lh):
    for ln in wrap(d, text, fnt, maxw): d.text((x, y), ln, font=fnt, fill=fill); y += lh
    return y


def pill(d, x, y, text, fnt, bg, fg, px=26, py=12):
    w = int(d.textlength(text, font=fnt)) + px * 2; h = fnt.size + py * 2
    d.rounded_rectangle([x, y, x + w, y + h], radius=h // 2, fill=bg); d.text((x + px, y + py - 2), text, font=fnt, fill=fg); return w, h


def mk(sub): os.makedirs(f'{OUT}/{sub}', exist_ok=True); return f'{OUT}/{sub}/'


camp = mk('campaign'); kit = mk('brandkit'); docs = mk('pdfs'); vid = mk('video'); logos = mk('logos'); ill = mk('illustrations'); comms = mk('comms'); icons = mk('icons')
P = 'Canva_NewCoSecurity_'
# 1 safety social
im = Image.new('RGB', (1080, 1080), NAVY); d = ImageDraw.Draw(im)
d.ellipse([620, -220, 1300, 460], fill=(0, 104, 160)); d.ellipse([-260, 720, 380, 1360], fill=(0, 72, 116))
pill(d, 80, 90, 'OFFICER SAFETY', BOLD(28), ORANGE, WHITE)
y = block(d, 80, 230, 'SAFETY FIRST, EVERY SHIFT', HEAD(170), WHITE, 920, 170)
block(d, 80, y + 30, 'Allow extra time on your commute and report hazards to your field supervisor.', BODY(44), ICE, 860, 60)
d.rectangle([0, 900, 1080, 1080], fill=WHITE); logo(im, 80, 950, 70)
im.save(camp + P + 'Safety-First_Social-1080x1080.png')
# 2 open enrollment banner
im = Image.new('RGB', (1200, 628), AIR); d = ImageDraw.Draw(im)
d.rectangle([0, 0, 760, 628], fill=NAVY); d.polygon([(760, 0), (900, 0), (760, 628)], fill=NAVY)
d.rectangle([900, 0, 1200, 628], fill=BLUE); d.polygon([(900, 0), (1040, 0), (900, 628)], fill=AIR)
pill(d, 60, 60, 'HR | BENEFITS', BOLD(22), ORANGE, WHITE, 20, 10)
y = block(d, 60, 140, 'REVIEW YOUR 2027 BENEFITS CHOICES', HEAD(96), WHITE, 660, 96)
block(d, 60, y + 14, 'A few minutes in the pay and benefits portal now means no surprises in January.', BODY(26), ICE, 620, 38)
d.rounded_rectangle([60, 520, 360, 580], radius=10, fill=ORANGE); d.text((92, 534), 'Review my choices', font=BOLD(24), fill=WHITE)
d.rectangle([930, 60, 1170, 150], fill=WHITE); logo(im, 944, 84, 40)
im.save(camp + P + 'Open-Enrollment_Banner-1200x628.png')
# 3 town hall
im = Image.new('RGB', (1920, 1080), DEEP); d = ImageDraw.Draw(im)
d.ellipse([1200, -300, 2200, 700], fill=(0, 64, 104)); d.ellipse([1400, 500, 2100, 1200], fill=(0, 87, 137))
pill(d, 120, 120, 'LEADERSHIP', BOLD(34), ORANGE, WHITE, 32, 14)
y = block(d, 120, 250, 'QUARTERLY TOWN HALL', HEAD(260), WHITE, 1600, 260)
y = block(d, 120, y + 10, 'Our priorities this quarter: safety, service and better tools for your day.', BODY(52), ICE, 1300, 70)
d.text((120, y + 50), 'Join live or watch the recap in the app. Bring your questions.', font=BOLD(40), fill=WHITE)
d.rectangle([0, 940, 1920, 1080], fill=WHITE); logo(im, 120, 975, 70)
t = 'Thank you for every shift.'; d.text((1920 - 120 - d.textlength(t, font=BOLD(34)), 990), t, font=BOLD(34), fill=NAVY)
im.save(camp + P + 'Town-Hall_Invite-1920x1080.png')
# 4 spotlight template
im = Image.new('RGB', (1080, 1350), AIR); d = ImageDraw.Draw(im)
d.rectangle([0, 0, 1080, 230], fill=NAVY); d.text((80, 50), 'OFFICER SPOTLIGHT', font=HEAD(120), fill=WHITE)
d.ellipse([290, 300, 790, 800], fill=WHITE, outline=ORANGE, width=10); d.text((540 - d.textlength('Photo', font=BOLD(36)) / 2, 530), 'Photo', font=BOLD(36), fill=(120, 140, 170))
d.text((540 - d.textlength('Officer name', font=HEAD(84)) / 2, 840), 'Officer name', font=HEAD(84), fill=NAVY)
t = 'Role | Region | Site type'; d.text((540 - d.textlength(t, font=BODY(38)) / 2, 940), t, font=BODY(38), fill=BLUE)
block(d, 140, 1030, 'Add a sentence about what this person did and why it mattered to colleagues or clients.', BODY(34), (40, 60, 90), 800, 48)
d.rectangle([0, 1230, 1080, 1350], fill=WHITE); logo(im, 80, 1262, 60)
im.save(camp + P + 'Officer-Spotlight_Template-1080x1350.png')
# 5 service alert
im = Image.new('RGB', (1200, 300), ORANGE); d = ImageDraw.Draw(im)
d.text((60, 44), 'SERVICE ALERT', font=BOLD(30), fill=(255, 230, 214))
d.text((60, 90), 'CHECK THE LATEST STATUS BEFORE YOU START', font=HEAD(72), fill=WHITE)
d.text((60, 205), 'Open NewCo Assistant and ask: Is there an outage right now?', font=BODY(30), fill=(255, 240, 230))
im.save(camp + P + 'Service-Alert_Header-1200x300.png')
# 6 recognition story
im = Image.new('RGB', (1080, 1920), NAVY); d = ImageDraw.Draw(im)
d.ellipse([-300, 1200, 700, 2200], fill=(0, 104, 160)); d.ellipse([500, -300, 1400, 600], fill=(0, 70, 112))
pill(d, 80, 140, 'THANK AN OFFICER', BOLD(32), ORANGE, WHITE, 30, 14)
y = block(d, 80, 380, 'THANK A COLLEAGUE FOR SHOWING UP', HEAD(210), WHITE, 920, 200)
block(d, 80, y + 40, 'A short note in the app goes a long way. Recognize someone from your site or branch this week.', BODY(46), ICE, 880, 64)
d.rectangle([0, 1700, 1080, 1920], fill=WHITE); logo(im, 80, 1765, 76)
im.save(camp + P + 'Recognition-Story_1080x1920.png')
# 7 assistant promo
im = Image.new('RGB', (1200, 628), NAVY); d = ImageDraw.Draw(im)
d.ellipse([800, -200, 1400, 400], fill=(0, 104, 160))
pill(d, 60, 50, 'NEWCO ASSISTANT', BOLD(24), ORANGE, WHITE, 22, 10)
y = block(d, 60, 120, 'ASK NEWCO ASSISTANT. GET ANSWERS IN SECONDS.', HEAD(88), WHITE, 900, 90)
for n, t in enumerate(['Where is my pay stub?', 'What is new in my region?', 'What is the sick leave policy?']):
    yy = y + 24 + n * 66; d.rounded_rectangle([60, yy, 760, yy + 52], radius=26, fill=WHITE); d.text((90, yy + 10), t, font=BODY(28), fill=NAVY)
d.rectangle([0, 570, 1200, 628], fill=WHITE); logo(im, 60, 578, 40)
im.save(camp + P + 'NewCo-Assistant_Promo-1200x628.png')
# 8 brand kit
im = Image.new('RGB', (1920, 1080), WHITE); d = ImageDraw.Draw(im)
d.text((100, 60), 'NEWCO SECURITY BRAND KIT', font=HEAD(120), fill=NAVY); d.text((100, 200), 'Colors and type used across the intranet, email and campaign templates', font=BODY(34), fill=MUTE)
logo(im, 1920 - 100 - 440, 90, 86)
sw = [('Navy', NAVY, '#005789'), ('Blue', BLUE, '#008CCC'), ('Deep navy', DEEP, '#10253F'), ('Link blue', LINK, '#0073A8'), ('Orange', ORANGE, '#E06C2A'), ('Air', AIR, '#EDF4F8')]
for n, (nm, c, h) in enumerate(sw):
    x = 100 + n * 290; d.rounded_rectangle([x, 330, x + 250, 560], radius=18, fill=c, outline=(210, 218, 230), width=2); d.text((x, 580), nm, font=BOLD(30), fill=NAVY); d.text((x, 622), h, font=BODY(28), fill=MUTE)
d.text((100, 760), 'Headlines', font=BOLD(26), fill=BLUE); d.text((100, 800), 'CONDENSED CAPITALS', font=HEAD(100), fill=NAVY)
d.text((1000, 760), 'Body', font=BOLD(26), fill=BLUE); d.text((1000, 800), 'Montserrat Regular and Bold', font=BODY(52), fill=NAVY)
d.rectangle([0, 1000, 1920, 1080], fill=NAVY); d.text((100, 1022), 'Brand guidelines | Corporate Communications', font=BODY(26), fill=ICE)
im.save(kit + P + 'Brand-Kit_Colors-and-Type-1920x1080.png')
# logos
LOGO_C.resize((1600, round(1600 * LOGO_C.height / LOGO_C.width)), Image.LANCZOS).save(logos + 'newco-universal-logo-color.png')
LOGO_W.resize((1600, round(1600 * LOGO_W.height / LOGO_W.width)), Image.LANCZOS).save(logos + 'newco-universal-logo-white.png')
Image.open(ASSETS + 'out/icon-square.png').save(logos + 'newco-universal-icon-square.png')
# ---- illustrations (flat, transparent 1200x900)
def canvas(): im = Image.new('RGBA', (1200, 900), (0, 0, 0, 0)); return im, ImageDraw.Draw(im)
# a shield
im, d = canvas(); d.ellipse([200, 100, 1000, 800], fill=AIR)
d.polygon([(600, 140), (900, 250), (880, 520), (600, 760), (320, 520), (300, 250)], fill=NAVY)
d.polygon([(600, 190), (850, 280), (835, 500), (600, 700), (365, 500), (350, 280)], fill=BLUE)
d.line([(470, 450), (570, 550), (760, 340)], fill=WHITE, width=46, joint='curve'); d.ellipse([140, 560, 260, 680], fill=ORANGE); d.ellipse([930, 140, 1010, 220], fill=ORANGE)
im.save(ill + P + 'illustration-shield-safety.png')
# b calendar
im, d = canvas(); d.rounded_rectangle([220, 140, 980, 780], radius=40, fill=WHITE, outline=SLATE, width=6); d.rounded_rectangle([220, 140, 980, 300], radius=40, fill=NAVY); d.rectangle([220, 240, 980, 300], fill=NAVY)
for x in (360, 840): d.rounded_rectangle([x - 18, 90, x + 18, 200], radius=16, fill=ORANGE)
for r in range(3):
    for c in range(5):
        x = 270 + c * 135; y = 340 + r * 135; d.rounded_rectangle([x, y, x + 105, y + 105], radius=16, fill=AIR)
for r, c in ((0, 1), (1, 2), (1, 3), (2, 0), (2, 4)): x = 270 + c * 135; y = 340 + r * 135; d.rounded_rectangle([x, y, x + 105, y + 105], radius=16, fill=BLUE)
x = 270 + 2 * 135; y = 340; d.rounded_rectangle([x, y, x + 105, y + 105], radius=16, fill=ORANGE)
im.save(ill + P + 'illustration-shift-calendar.png')
# c phone notification
im, d = canvas(); d.ellipse([180, 120, 1020, 800], fill=AIR)
d.rounded_rectangle([420, 90, 780, 810], radius=60, fill=DEEP); d.rounded_rectangle([440, 130, 760, 770], radius=36, fill=WHITE)
d.rounded_rectangle([470, 170, 730, 250], radius=20, fill=NAVY); d.ellipse([490, 190, 530, 230], fill=WHITE)
for i, (c, w) in enumerate(((BLUE, 220), (SLATE, 200), (SLATE, 240))): d.rounded_rectangle([470, 290 + i * 120, 470 + w + 20, 380 + i * 120], radius=20, fill=c)
d.ellipse([700, 120, 800, 220], fill=ORANGE); d.text((738, 138), '1', font=BOLD(54), fill=WHITE)
d.ellipse([220, 560, 330, 670], fill=BLUE); d.ellipse([880, 220, 950, 290], fill=NAVY)
im.save(ill + P + 'illustration-phone-notification.png')
# d pay document
im, d = canvas(); d.ellipse([200, 100, 1000, 800], fill=AIR)
d.rounded_rectangle([340, 130, 860, 770], radius=30, fill=WHITE, outline=SLATE, width=6)
d.rounded_rectangle([390, 190, 640, 230], radius=12, fill=NAVY)
for i in range(5): d.rounded_rectangle([390, 280 + i * 70, 810, 310 + i * 70], radius=12, fill=SLATE if i % 2 else AIR)
d.rounded_rectangle([390, 650, 640, 720], radius=18, fill=BLUE)
d.ellipse([740, 600, 900, 760], fill=ORANGE); d.line([(780, 680), (815, 715), (865, 645)], fill=WHITE, width=18, joint='curve')
im.save(ill + P + 'illustration-pay-stub-document.png')
# ---- comms
im = Image.new('RGB', (1200, 300), NAVY); d = ImageDraw.Draw(im); d.ellipse([850, -200, 1350, 300], fill=(0, 104, 160)); logo(im, 60, 70, 66, True)
d.text((60, 175), 'NEWCO TODAY | WEEKLY NEWSLETTER', font=HEAD(64), fill=WHITE); d.rectangle([0, 292, 1200, 300], fill=ORANGE)
im.save(comms + 'NewCo-Today_Newsletter-Header-1200x300.png')
im = Image.new('RGB', (600, 400), AIR); d = ImageDraw.Draw(im); d.rectangle([0, 0, 600, 90], fill=NAVY); logo(im, 24, 22, 46, True)
d.text((30, 140), 'NEWCO TODAY', font=HEAD(110), fill=NAVY); block(d, 30, 250, 'The week at NewCo Security, in about three minutes.', BODY(24), MUTE, 540, 34)
d.rectangle([30, 335, 190, 345], fill=ORANGE)
im.save(comms + 'NewCo-Today_Thumbnail-600x400.png')
# ---- launchpad tiles into the icons set
for f in sorted(set(glob.glob(ASSETS + 'tiles_out*/tile-*.png'))): shutil.copy(f, icons + 'newco-' + os.path.basename(f))
# ---- PDFs (US Letter at 150 dpi)
W, H = 1275, 1650
def page(): im = Image.new('RGB', (W, H), WHITE); return im, ImageDraw.Draw(im)
im, d = page(); d.rectangle([0, 0, W, 380], fill=NAVY); logo(im, 80, 60, 70, True); pill(d, 80, 190, 'OFFICER SAFETY', BOLD(26), ORANGE, WHITE, 24, 10)
d.text((80, 250), 'WINTER DRIVING AND SITE SAFETY', font=HEAD(100), fill=WHITE)
y = block(d, 80, 440, 'Wet roads, early darkness and holiday traffic change the way we get to work and move around a site. A few habits keep everyone safer.', BODY(40), CHAR, 1100, 56); y += 20
for t in ['Leave early and allow extra time for your commute.', 'Wear your high-visibility gear on exterior posts after dark.', 'Report slippery walkways, broken lighting and blocked exits to your field supervisor.', 'If you do not feel safe, say so. Your supervisor and your branch office will help.']:
    d.ellipse([84, y + 14, 104, y + 34], fill=ORANGE); y = block(d, 124, y, t, BODY(36), CHAR, 1060, 50) + 14
d.rounded_rectangle([80, y + 30, W - 80, y + 230], radius=24, fill=AIR); block(d, 120, y + 62, 'Questions? Ask your field supervisor, your branch office or Human Resources. In an emergency, follow your site procedures.', BODY(34), NAVY, 1030, 48)
d.rectangle([0, H - 110, W, H], fill=NAVY); d.text((80, H - 72), 'NewCo Security | Safety and Operations Support', font=BODY(28), fill=ICE)
im.save(docs + 'NewCo_Winter-Safety_Flyer_Print.pdf', 'PDF', resolution=150)
im, d = page(); d.rectangle([0, 0, W, 300], fill=NAVY); logo(im, 80, 60, 64, True); d.text((80, 150), 'YOUR BENEFITS, IN ONE PAGE', font=HEAD(110), fill=WHITE)
y = block(d, 80, 350, 'Take a few minutes to review your choices for next year. Your current elections carry over only where your plan allows, so check each one.', BODY(36), CHAR, 1100, 52); y += 20
for head, body in [('Medical, dental and vision', 'Compare plan options and confirm who is covered.'), ('Retirement savings', 'Review your contribution and beneficiary information.'), ('Time off and wellbeing', 'See your leave benefits and the wellness programs.'), ('Family support', 'Check dependent care and Employee Assistance Program options.')]:
    d.rounded_rectangle([80, y, W - 80, y + 150], radius=20, fill=AIR); d.text((120, y + 24), head, font=BOLD(34), fill=NAVY); block(d, 120, y + 78, body, BODY(30), CHAR, 1000, 42); y += 176
y = block(d, 80, y + 20, 'Where to go: open the pay and benefits portal from the Launchpad in the app. Need help? Contact Human Resources or ask your supervisor.', BODY(34), CHAR, 1100, 50)
d.rectangle([0, H - 110, W, H], fill=NAVY); d.text((80, H - 72), 'NewCo Security | Human Resources', font=BODY(28), fill=ICE)
im.save(docs + 'NewCo_Open-Enrollment_One-Pager.pdf', 'PDF', resolution=150)
im, d = page(); logo(im, 80, 80, 80); d.text((80, 190), 'BRAND QUICK REFERENCE', font=HEAD(110), fill=NAVY); d.rectangle([0, 326, W, 334], fill=ORANGE)
d.text((80, 380), 'Colors', font=BOLD(36), fill=BLUE)
for n, (nm, c, h) in enumerate(sw):
    x = 80 + (n % 3) * 385; y0 = 440 + (n // 3) * 250; d.rounded_rectangle([x, y0, x + 340, y0 + 130], radius=16, fill=c, outline=SLATE, width=2); d.text((x, y0 + 146), nm, font=BOLD(28), fill=NAVY); d.text((x, y0 + 182), h, font=BODY(26), fill=MUTE)
d.text((80, 980), 'Type', font=BOLD(36), fill=BLUE); d.text((80, 1030), 'HEADLINES IN CONDENSED CAPITALS', font=HEAD(70), fill=NAVY); d.text((80, 1120), 'Body copy in Montserrat, 16 px or larger on mobile.', font=BODY(34), fill=CHAR)
d.text((80, 1220), 'Voice', font=BOLD(36), fill=BLUE); block(d, 80, 1280, 'Warm, direct and respectful. Say "employees" and "officers". Lead with the answer, keep sentences short, and point to the next step.', BODY(34), CHAR, 1100, 48)
d.text((80, 1450), 'Logo', font=BOLD(36), fill=BLUE); block(d, 80, 1510, 'Use the color logo on light backgrounds and the white logo on navy. Leave clear space around the swoosh.', BODY(30), CHAR, 1100, 42)
d.rectangle([0, H - 80, W, H], fill=NAVY)
im.save(docs + 'NewCo_Brand-Guidelines_Quick-Reference.pdf', 'PDF', resolution=150)


def vid_from(png, out, w, h, secs=6):
    vf = f"scale={w * 2}:{h * 2},zoompan=z='min(zoom+0.0008,1.12)':d={secs * 25}:s={w}x{h}:fps=25,fade=t=in:st=0:d=0.6,fade=t=out:st={secs - 0.6}:d=0.6,format=yuv420p"
    r = subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-loop', '1', '-i', png, '-t', str(secs), '-vf', vf, '-c:v', 'libx264', '-preset', 'fast', '-crf', '24', '-movflags', '+faststart', out], capture_output=True, text=True)
    print(os.path.basename(out), r.returncode, r.stderr[:160])


vid_from(camp + P + 'Safety-First_Social-1080x1080.png', vid + P + 'Safety-First_Motion-1080x1080.mp4', 1080, 1080)
vid_from(camp + P + 'Recognition-Story_1080x1920.png', vid + P + 'Recognition-Story_Motion-1080x1920.mp4', 1080, 1920)
vid_from(camp + P + 'Town-Hall_Invite-1920x1080.png', vid + P + 'Town-Hall_Teaser-Motion-1920x1080.mp4', 1920, 1080)
print('done', OUT)
