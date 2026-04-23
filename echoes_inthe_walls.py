"""
╔══════════════════════════════════════════════════════════════╗
║          ECHOES IN THE WALLS  —  v2 (single-file)           ║
║          Pure pygame horror raycasting game                  ║
║                                                              ║
║  Controls:  W/S or ↑/↓  = move                              ║
║             ←/→          = turn                              ║
║             Q / E        = strafe                            ║
║             M            = toggle minimap                    ║
║             ESC          = quit  |  R = restart (after death)║
╚══════════════════════════════════════════════════════════════╝
"""

import pygame, math, random, sys, struct, wave, io

# ═══════════════════════════════════════════════════════════════
# SETTINGS
# ═══════════════════════════════════════════════════════════════
SW, SH      = 960, 600
HALF_H      = SH // 2
FPS         = 60
FOV         = math.pi / 3
HALF_FOV    = FOV / 2
NUM_RAYS    = 120          # vertical strips (lower = faster)
DELTA_ANG   = FOV / NUM_RAYS
STRIP_W     = SW // NUM_RAYS
MAX_DEPTH   = 20
PROJ_DIST   = (SW / 2) / math.tan(HALF_FOV)

P_SPEED     = 0.045
P_ROT       = 0.032
P_RADIUS    = 0.22

SAN_MAX     = 100.0
SAN_DRAIN   = 0.025        # per frame in normal dark
SAN_DRAIN_D = 0.07         # per frame in DARK zone
SAN_REGEN   = 0.012        # per frame in LIGHT zone
SAN_ENEMY   = 0.25         # per frame enemy visible

E_SPEED_MIN = 0.012
E_SPEED_MAX = 0.048
E_DETECT    = 7.0
E_KILL_DIST = 0.65
HEAT_DECAY  = 0.994

WALL=1; EMPTY=0; LIGHT=2; DARK=3

# ═══════════════════════════════════════════════════════════════
# MAP  (1=wall, 0=open, 2=lit safe zone, 3=dark zone)
# ═══════════════════════════════════════════════════════════════
RAW_MAP = [
    [1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1],
    [1,2,0,0,0,0,0,1,0,0,0,0,0,1,0,0,0,0,2,1],
    [1,0,0,0,0,0,0,1,0,0,0,0,0,1,0,0,0,0,0,1],
    [1,0,0,1,1,0,0,0,0,0,0,0,0,0,0,0,1,1,0,1],
    [1,0,0,1,0,0,0,0,0,1,1,1,0,0,0,0,0,1,0,1],
    [1,0,0,0,0,0,0,0,0,1,3,1,0,0,0,0,0,0,0,1],
    [1,0,0,0,0,1,0,0,0,1,3,1,0,0,0,1,0,0,0,1],
    [1,1,0,0,0,1,0,0,0,1,3,1,0,0,0,1,0,0,1,1],
    [1,0,0,0,0,1,0,0,0,0,0,0,0,0,0,1,0,0,0,1],
    [1,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,1],
    [1,0,0,1,0,0,0,0,0,0,3,0,0,0,0,0,0,1,0,1],
    [1,0,0,1,1,0,0,0,0,0,3,0,0,0,0,0,1,1,0,1],
    [1,0,0,0,0,0,0,1,0,0,0,0,0,0,1,0,0,0,0,1],
    [1,0,0,0,0,0,0,1,0,0,0,0,0,0,1,0,0,0,0,1],
    [1,0,1,1,0,0,0,0,0,0,0,0,0,0,0,0,0,1,1,1],
    [1,0,0,1,0,0,0,0,0,1,0,1,0,0,0,0,0,1,0,1],
    [1,0,0,0,0,0,0,0,0,1,0,1,0,0,0,0,0,0,0,1],
    [1,2,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,2,1],
    [1,0,0,0,0,0,1,0,0,0,0,0,0,0,1,0,0,0,0,1],
    [1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1],
]
MAP_W = len(RAW_MAP[0])
MAP_H = len(RAW_MAP)

def map_cell(cx, cy):
    if 0 <= cx < MAP_W and 0 <= cy < MAP_H:
        return RAW_MAP[cy][cx]
    return WALL

def is_wall(cx, cy):
    return map_cell(cx, cy) == WALL

def walkable(x, y):
    r = P_RADIUS
    for dx in (-r, 0, r):
        for dy in (-r, 0, r):
            if is_wall(int(x+dx), int(y+dy)):
                return False
    return True

def open_cells():
    pts = []
    for r in range(MAP_H):
        for c in range(MAP_W):
            if RAW_MAP[r][c] == EMPTY:
                pts.append((c+0.5, r+0.5))
    return pts

OPEN_CELLS = open_cells()

# ═══════════════════════════════════════════════════════════════
# PROCEDURAL AUDIO  (no files needed)
# ═══════════════════════════════════════════════════════════════
SR = 22050   # sample rate

def _pack(samples):
    data = bytearray()
    for s in samples:
        v = int(max(-1.0, min(1.0, s)) * 32767)
        data += struct.pack('<h', v)
    return bytes(data)

def _to_sound(samples):
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(SR)
        wf.writeframes(_pack(samples))
    buf.seek(0)
    return pygame.mixer.Sound(buf)

def gen_footstep():
    n = int(0.09*SR)
    return _to_sound([math.exp(-i/(n*0.18))*random.uniform(-0.45,0.45) for i in range(n)])

def gen_drone():
    n = int(4.0*SR)
    smp=[]
    for i in range(n):
        t=i/SR
        s=0.12*math.sin(2*math.pi*55*t)+0.07*math.sin(2*math.pi*82*t+0.5)+0.04*math.sin(2*math.pi*110*t+1.1)
        s*=(0.8+0.2*math.sin(2*math.pi*0.25*t))
        fi=min(1.0,i/(SR*0.5)); fo=min(1.0,(n-i)/(SR*0.5))
        smp.append(s*fi*fo)
    return _to_sound(smp)

def gen_heartbeat():
    n=int(1.1*SR); smp=[0.0]*n
    for ts in (int(0.05*SR), int(0.28*SR)):
        for i in range(int(0.13*SR)):
            if ts+i<n:
                env=math.exp(-i/(0.035*SR))
                smp[ts+i]+=env*0.55*math.sin(2*math.pi*58*(i/SR))
    return _to_sound(smp)

def gen_whisper():
    dur=random.uniform(1.2,2.8); n=int(dur*SR); smp=[]
    for i in range(n):
        t=i/SR
        mod=0.5+0.5*math.sin(2*math.pi*1.1*t)
        s=random.uniform(-1,1)*0.18*mod
        fi=min(1.0,i/(SR*0.35)); fo=min(1.0,(n-i)/(SR*0.35))
        smp.append(s*fi*fo)
    return _to_sound(smp)

def gen_stinger():
    n=int(0.45*SR); smp=[]
    for i in range(n):
        t=i/SR; env=math.exp(-i/(n*0.4))
        smp.append(env*0.4*(math.sin(2*math.pi*200*t)+0.5*math.sin(2*math.pi*311*t)))
    return _to_sound(smp)

# ═══════════════════════════════════════════════════════════════
# WALL TEXTURES  (procedural pygame Surfaces)
# ═══════════════════════════════════════════════════════════════
TEX_SIZE = 64

def make_wall_texture():
    s=pygame.Surface((TEX_SIZE,TEX_SIZE))
    for y in range(TEX_SIZE):
        for x in range(TEX_SIZE):
            row=y//12; off=(row%2)*8
            if y%12==0 or (x+off)%18==0:
                c=(35,25,20)
            else:
                noise=random.randint(-8,8)
                c=(95+noise,72+noise,58+noise)
            s.set_at((x,y),c)
    return s

def make_dark_texture():
    s=pygame.Surface((TEX_SIZE,TEX_SIZE))
    for y in range(TEX_SIZE):
        for x in range(TEX_SIZE):
            row=y//10; off=(row%2)*5
            if y%10==0 or (x+off)%14==0:
                c=(20,5,20)
            else:
                noise=random.randint(-5,5)
                c=(55+noise,20+noise,55+noise)
            s.set_at((x,y),c)
    return s

# ═══════════════════════════════════════════════════════════════
# DDA RAYCASTER
# ═══════════════════════════════════════════════════════════════
class Raycaster:
    def __init__(self, screen):
        self.screen   = screen
        self.zbuf     = [0.0]*NUM_RAYS
        self.wall_tex  = make_wall_texture()
        self.dark_tex  = make_dark_texture()
        # Pre-slice textures into columns for fast lookup
        self._wall_cols = self._slice_tex(self.wall_tex)
        self._dark_cols = self._slice_tex(self.dark_tex)

    def _slice_tex(self, tex):
        """Pre-slice texture into TEX_SIZE column surfaces."""
        cols = []
        for x in range(TEX_SIZE):
            col_surf = pygame.Surface((1, TEX_SIZE))
            for y in range(TEX_SIZE):
                col_surf.set_at((0,y), tex.get_at((x,y)))
            cols.append(col_surf)
        return cols

    def render(self, px, py, angle, sanity, flicker):
        scr    = self.screen
        # Shade factor from sanity (1.0=normal, 0=pitch black)
        san_f  = 0.35 + 0.65*(sanity/SAN_MAX)

        # ── Sky / floor gradients ──────────────────────────────
        for y in range(HALF_H):
            v = int(4 + (HALF_H-y)/HALF_H * 10)
            pygame.draw.line(scr,(v,v//2,v//2),(0,y),(SW-1,y))
        for y in range(HALF_H, SH):
            v = int(8 + (y-HALF_H)/HALF_H * 8)
            pygame.draw.line(scr,(v,v//3,v//3),(0,y),(SW-1,y))

        # ── Ray loop ───────────────────────────────────────────
        ray_a = angle - HALF_FOV
        for col in range(NUM_RAYS):
            dist, side, wall_x, cell_type = self._cast(px, py, ray_a)
            cos_a = math.cos(ray_a - angle)
            perp  = max(0.05, dist * cos_a)
            self.zbuf[col] = perp

            wall_h = min(SH, int(PROJ_DIST / perp))
            top    = max(0, HALF_H - wall_h//2)
            bot    = min(SH, HALF_H + wall_h//2)
            draw_h = bot - top

            if draw_h <= 0:
                ray_a += DELTA_ANG
                continue

            # Choose texture set
            tex_cols = self._dark_cols if cell_type == DARK else self._wall_cols
            tx = int(wall_x * TEX_SIZE) % TEX_SIZE
            col_surf = tex_cols[tx]

            # Scale texture column to wall height
            scaled = pygame.transform.scale(col_surf, (STRIP_W, draw_h))

            # Compute shade: distance + side darkening + flicker + sanity
            shade = max(0.0, 1.0 - perp/MAX_DEPTH)
            if side == 1: shade *= 0.75
            shade *= flicker * san_f
            shade = max(0.0, min(1.0, shade))

            # Apply shade via a dark overlay blended onto the strip
            scaled.set_alpha(255)
            dark_over = pygame.Surface((STRIP_W, draw_h), pygame.SRCALPHA)
            dark_a    = int((1.0-shade)*240)
            dark_over.fill((0,0,0,dark_a))
            scr.blit(scaled,    (col*STRIP_W, top))
            scr.blit(dark_over, (col*STRIP_W, top))

            ray_a += DELTA_ANG

    def _cast(self, ox, oy, angle):
        """DDA ray cast. Returns (dist, side, wall_x, cell_type)."""
        rc = math.cos(angle); rs = math.sin(angle)
        rc = rc if abs(rc)>1e-9 else 1e-9
        rs = rs if abs(rs)>1e-9 else 1e-9

        mx,my   = int(ox),int(oy)
        sx      = 1 if rc>0 else -1
        sy      = 1 if rs>0 else -1
        tmx     = ((mx+(1 if rc>0 else 0))-ox)/rc
        tmy     = ((my+(1 if rs>0 else 0))-oy)/rs
        tdx,tdy = abs(1/rc), abs(1/rs)
        side    = 0

        for _ in range(MAX_DEPTH*2):
            if tmx<tmy: tmx+=tdx; mx+=sx; side=0
            else:       tmy+=tdy; my+=sy; side=1
            ct = map_cell(mx,my)
            if ct==WALL or ct==DARK:
                break

        if side==0:
            dist   = (mx-ox+(0 if sx>0 else 1))/rc
            wall_x = oy+dist*rs
        else:
            dist   = (my-oy+(0 if sy>0 else 1))/rs
            wall_x = ox+dist*rc
        wall_x -= math.floor(wall_x)
        return max(0.1,dist), side, wall_x, map_cell(mx,my)

# ═══════════════════════════════════════════════════════════════
# ENEMY AI — heatmap + 4-state machine
# ═══════════════════════════════════════════════════════════════
class Enemy:
    def __init__(self):
        self.x      = MAP_W-2.5
        self.y      = MAP_H-2.5
        self.angle  = 0.0
        self.speed  = E_SPEED_MIN
        self.state  = "IDLE"          # IDLE PATROL HUNT AMBUSH
        self.s_timer= 0               # frames until next state eval
        self.patrol_target = None
        self.hunt_target   = None

        self.dist   = 999.0
        self.in_los = False
        self.visible_to_player = False   # used by HUD / sanity

        # Heatmap
        self.heatmap = [[0.0]*MAP_W for _ in range(MAP_H)]
        # Behaviour memory
        self.hide_count   = 0
        self.run_vec      = (0.0,0.0)
        self.last_ppos    = None
        self.consec_hunt  = 0
        self.tele_cd      = 0
        self.game_frames  = 0

    # ── Heatmap ───────────────────────────────────────────────
    def heat_update(self, px, py):
        cx,cy = int(px),int(py)
        for r in range(MAP_H):
            for c in range(MAP_W):
                self.heatmap[r][c] *= HEAT_DECAY
        for dr in range(-1,2):
            for dc in range(-1,2):
                nr,nc=cy+dr,cx+dc
                if 0<=nr<MAP_H and 0<=nc<MAP_W and not is_wall(nc,nr):
                    w=1.0 if (dr==0 and dc==0) else 0.55
                    self.heatmap[nr][nc]=min(1.0,self.heatmap[nr][nc]+w)

    def hottest(self, min_dist=2):
        best,bpos = -1,(MAP_W//2,MAP_H//2)
        ex,ey=int(self.x),int(self.y)
        for r in range(MAP_H):
            for c in range(MAP_W):
                if is_wall(c,r): continue
                if math.hypot(c-ex,r-ey)<min_dist: continue
                if self.heatmap[r][c]>best:
                    best=self.heatmap[r][c]; bpos=(c,r)
        return bpos[0]+0.5, bpos[1]+0.5

    # ── LOS ───────────────────────────────────────────────────
    def los_check(self, px, py):
        dx,dy = px-self.x, py-self.y
        self.dist = math.hypot(dx,dy)
        if self.dist > E_DETECT:
            self.in_los=False; return False
        steps=max(1,int(self.dist*12))
        sx,sy=dx/steps, dy/steps
        for i in range(1,steps):
            if is_wall(int(self.x+sx*i), int(self.y+sy*i)):
                self.in_los=False; return False
        self.in_los=True; return True

    # ── Main update ───────────────────────────────────────────
    def update(self, px, py):
        self.game_frames += 1
        # Speed ramp over ~8 minutes
        ramp = min(1.0, self.game_frames/(FPS*480))
        self.speed = E_SPEED_MIN + ramp*(E_SPEED_MAX-E_SPEED_MIN)

        self.heat_update(px, py)

        # Track player movement vector
        if self.last_ppos:
            vx,vy = px-self.last_ppos[0], py-self.last_ppos[1]
            m = math.hypot(vx,vy)
            if m>0.001: self.run_vec=(vx/m, vy/m)
        self.last_ppos=(px,py)

        has_los = self.los_check(px,py)
        self.visible_to_player = has_los and self.dist < E_DETECT*0.7

        if self.tele_cd>0: self.tele_cd-=1
        self.s_timer=max(0,self.s_timer-1)

        # ── Transitions ───────────────────────────────────────
        if has_los:
            self.state="HUNT"; self.consec_hunt+=1
            if self.consec_hunt>FPS*4:
                vx,vy=self.run_vec
                if math.hypot(vx,vy)>0.1:
                    self.state="AMBUSH"; self.consec_hunt=0
        else:
            if self.state=="HUNT":
                self.hide_count+=1
                self.hunt_target=self.hottest()
                self.state="HUNT"; self.s_timer=FPS*10
                self.consec_hunt=0
            elif self.state=="AMBUSH":
                self._teleport_ambush(px,py)
                self.state="PATROL"; self.s_timer=FPS*6
            elif self.s_timer==0:
                if self.state=="IDLE":
                    self.state="PATROL"
                    self.patrol_target=self._rand_open()
                    self.s_timer=FPS*random.randint(5,14)
                else:
                    self.state="IDLE"
                    self.s_timer=FPS*random.randint(3,9)

        # ── Movement ───────────────────────────────────────────
        if self.state=="PATROL" and self.patrol_target:
            self._move_to(*self.patrol_target,1.0)
            if math.hypot(self.x-self.patrol_target[0],self.y-self.patrol_target[1])<0.35:
                self.patrol_target=self._rand_open()

        elif self.state=="HUNT":
            tgt=(px,py) if has_los else self.hunt_target
            if tgt: self._move_to(*tgt,1.5)
            # Re-acquire hottest if we reached heatmap target
            if (not has_los and self.hunt_target and
                    math.hypot(self.x-self.hunt_target[0],self.y-self.hunt_target[1])<0.4):
                self.hunt_target=self.hottest()

        elif self.state=="AMBUSH":
            tgt=self.hunt_target or (px,py)
            self._move_to(*tgt,1.7)

        # Passive teleport when far + not in LOS
        self._passive_tele(px,py,has_los)

    def _move_to(self, tx, ty, smul=1.0):
        dx,dy = tx-self.x, ty-self.y
        d=math.hypot(dx,dy)
        if d<0.05: return
        sp=self.speed*smul
        mx,my = dx/d*sp, dy/d*sp
        nx,ny = self.x+mx, self.y+my
        # Wall sliding
        if not is_wall(int(nx),int(self.y)): self.x=nx
        if not is_wall(int(self.x),int(ny)): self.y=ny
        self.angle=math.atan2(dy,dx)

    def _rand_open(self):
        return random.choice(OPEN_CELLS) if OPEN_CELLS else (1.5,1.5)

    def _teleport_ambush(self, px, py):
        if self.tele_cd>0: return
        vx,vy=self.run_vec
        tx=max(0.5,min(MAP_W-1.5, px+vx*6))
        ty=max(0.5,min(MAP_H-1.5, py+vy*6))
        if not is_wall(int(tx),int(ty)) and math.hypot(tx-px,ty-py)>2.0:
            self.x,self.y=tx,ty; self.hunt_target=(tx,ty)
            self.tele_cd=FPS*14

    def _passive_tele(self, px, py, has_los):
        if has_los or self.tele_cd>0 or self.dist<5.0: return
        chance=0.0003+0.0005*min(1.0,self.game_frames/(FPS*90))
        if random.random()<chance:
            tx,ty=self.hottest(min_dist=4)
            self.x,self.y=tx,ty; self.tele_cd=FPS*10

    def is_lethal(self):
        return self.dist < E_KILL_DIST

    def rel_angle(self, px, py, pangle):
        dx,dy=self.x-px, self.y-py
        a=math.atan2(dy,dx)-pangle
        while a>math.pi: a-=2*math.pi
        while a<-math.pi: a+=2*math.pi
        return a

# ═══════════════════════════════════════════════════════════════
# ENEMY SPRITE RENDERER
# ═══════════════════════════════════════════════════════════════
def make_enemy_surf(size=64):
    """Generate a creepy silhouette surface."""
    frames=[]
    for fi in range(3):
        s=pygame.Surface((size,size),pygame.SRCALPHA)
        bc=(150+fi*15, 0, 0, 210)
        ec=(255,240,180,255)
        pygame.draw.ellipse(s,bc,(14,18,36,46))     # body
        pygame.draw.ellipse(s,bc,(18,4,28,22))      # head
        ey=10+fi%2
        pygame.draw.circle(s,ec,(27,ey),4)          # eyes
        pygame.draw.circle(s,ec,(37,ey),4)
        pygame.draw.circle(s,(255,40,40,200),(27,ey),2)
        pygame.draw.circle(s,(255,40,40,200),(37,ey),2)
        frames.append(s)
    return frames

class EnemySprite:
    def __init__(self):
        self.frames      = make_enemy_surf(64)
        self.fi          = 0
        self.ftimer      = 0
        self.show        = True
        self.show_timer  = 0

    def draw(self, screen, px, py, pangle, enemy, zbuf):
        dx=enemy.x-px; dy=enemy.y-py
        dist=max(0.2,math.hypot(dx,dy))

        rel=enemy.rel_angle(px,py,pangle)
        if abs(rel)>HALF_FOV+0.15: return   # outside FOV

        sx = int((HALF_FOV+rel)/FOV * SW)

        # Probabilistic flicker (horror element)
        self.ftimer+=1
        if self.ftimer>=9:
            self.ftimer=0; self.fi=(self.fi+1)%3
            hide_p=max(0.0,(dist-2.5)/E_DETECT)*0.65
            self.show=random.random()>hide_p
        if not self.show: return

        ph=min(SH, int(PROJ_DIST/dist))
        pw=ph
        top=max(0, HALF_H-ph//2)

        raw=self.frames[self.fi]
        scaled=pygame.transform.scale(raw,(pw,ph))

        # Strip-by-strip z-test
        left=sx-pw//2
        for col in range(pw):
            scr_x=left+col
            if scr_x<0 or scr_x>=SW: continue
            ray_col=scr_x//STRIP_W
            if 0<=ray_col<NUM_RAYS and zbuf[ray_col]>dist:
                strip=scaled.subsurface((col,0,1,ph))
                screen.blit(strip,(scr_x,top))

# ═══════════════════════════════════════════════════════════════
# PLAYER
# ═══════════════════════════════════════════════════════════════
class Player:
    def __init__(self):
        self.x      = 1.5
        self.y      = 1.5
        self.angle  = 0.0
        self.sanity = SAN_MAX
        self.moving = False
        self.step_t = 0
        self.fear   = 0.0    # 0-1 visual intensity

    def handle_input(self, keys):
        sp=P_SPEED; rt=P_ROT; moved=False
        if keys[pygame.K_LEFT]:  self.angle-=rt
        if keys[pygame.K_RIGHT]: self.angle+=rt
        dx=math.cos(self.angle)*sp; dy=math.sin(self.angle)*sp
        if keys[pygame.K_w] or keys[pygame.K_UP]:
            if walkable(self.x+dx, self.y): self.x+=dx
            if walkable(self.x, self.y+dy): self.y+=dy
            moved=True
        if keys[pygame.K_s] or keys[pygame.K_DOWN]:
            if walkable(self.x-dx, self.y): self.x-=dx
            if walkable(self.x, self.y-dy): self.y-=dy
            moved=True
        sdx=math.cos(self.angle+math.pi/2)*sp
        sdy=math.sin(self.angle+math.pi/2)*sp
        if keys[pygame.K_q]:
            if walkable(self.x+sdx,self.y): self.x+=sdx
            if walkable(self.x,self.y+sdy): self.y+=sdy
            moved=True
        if keys[pygame.K_e]:
            if walkable(self.x-sdx,self.y): self.x-=sdx
            if walkable(self.x,self.y-sdy): self.y-=sdy
            moved=True
        self.angle%=(2*math.pi)
        self.moving=moved

    def update_sanity(self, enemy_visible):
        zone=map_cell(int(self.x),int(self.y))
        if zone==LIGHT:
            self.sanity=min(SAN_MAX,self.sanity+SAN_REGEN)
        elif zone==DARK:
            self.sanity=max(0,self.sanity-SAN_DRAIN_D)
        else:
            self.sanity=max(0,self.sanity-SAN_DRAIN)
        if enemy_visible:
            self.sanity=max(0,self.sanity-SAN_ENEMY)
        target_fear=(1.0-self.sanity/SAN_MAX)**2
        self.fear+=(target_fear-self.fear)*0.04

    def step_beat(self):
        if not self.moving: self.step_t=0; return False
        self.step_t+=1
        if self.step_t>=48: self.step_t=0; return True
        return False

# ═══════════════════════════════════════════════════════════════
# SOUND MANAGER
# ═══════════════════════════════════════════════════════════════
class SoundMgr:
    def __init__(self):
        pygame.mixer.init(frequency=SR,size=-16,channels=2,buffer=512)
        pygame.mixer.set_num_channels(16)
        print("Generating audio (one-time)...")
        self.snd_foot  = gen_footstep()
        self.snd_drone = gen_drone()
        self.snd_heart = gen_heartbeat()
        self.snd_sting = gen_stinger()
        self.whisper   = gen_whisper()

        self.ch_amb    = pygame.mixer.Channel(0)
        self.ch_foot   = pygame.mixer.Channel(1)
        self.ch_whisp  = pygame.mixer.Channel(2)
        self.ch_heart  = pygame.mixer.Channel(3)
        self.ch_sting  = pygame.mixer.Channel(4)

        self.ch_amb.play(self.snd_drone, loops=-1)
        self.ch_amb.set_volume(0.12)

        self.whisp_t   = random.randint(FPS*15, FPS*40)
        self.heart_t   = 0
        self.sting_cd  = 0

        self.flicker   = 1.0
        self.flic_t    = 0

    def update(self, player, enemy):
        san=player.sanity

        # Drone volume
        self.ch_amb.set_volume(min(1.0, 0.10+0.30*(1.0-san/SAN_MAX)))

        # Heartbeat
        if san<42:
            self.heart_t-=1
            bpm=58+int((1.0-san/42)*90)
            ivl=int(FPS*60/bpm)
            if self.heart_t<=0:
                vol=min(1.0,0.18+0.55*(1.0-san/42))
                self.ch_heart.set_volume(vol)
                self.ch_heart.play(self.snd_heart)
                self.heart_t=ivl

        # Whisper
        self.whisp_t-=1
        if self.whisp_t<=0:
            w=gen_whisper()
            self.ch_whisp.set_volume(min(1.0,0.12+0.30*(1.0-san/SAN_MAX)))
            self.ch_whisp.play(w)
            self.whisp_t=random.randint(FPS*12,FPS*32)

        # Directional stinger near enemy
        if self.sting_cd>0: self.sting_cd-=1
        if enemy.dist<3.0 and self.sting_cd==0:
            rel=enemy.rel_angle(player.x,player.y,player.angle)
            pan=math.sin(rel)
            vol=min(1.0,0.35*(1.0-enemy.dist/3.0))
            lv=vol*(1.0-max(0.0,pan)); rv=vol*(1.0+min(0.0,pan))
            self.ch_sting.set_volume(max(0,min(1,lv)),max(0,min(1,rv)))
            self.ch_sting.play(self.snd_sting)
            self.sting_cd=FPS*2

        # Light flicker
        self.flic_t-=1
        if self.flic_t<=0:
            if random.random()<0.14:
                self.flicker=random.uniform(0.35,0.85)
                self.flic_t=random.randint(1,5)
            else:
                self.flicker=1.0
                self.flic_t=random.randint(18,90)
        self.flicker+=(1.0-self.flicker)*0.25

    def play_footstep(self):
        if not self.ch_foot.get_busy():
            self.ch_foot.set_volume(0.22)
            self.ch_foot.play(self.snd_foot)

# ═══════════════════════════════════════════════════════════════
# HUD
# ═══════════════════════════════════════════════════════════════
class HUD:
    WHISPERS=["it sees you","turn around","don't run",
              "you can't hide","it knows","behind you",
              "no escape","it's closer","listen carefully"]

    def __init__(self):
        pygame.font.init()
        self.f_sm   = pygame.font.SysFont("monospace",14)
        self.f_med  = pygame.font.SysFont("monospace",20,bold=True)
        self.f_huge = pygame.font.SysFont("monospace",68,bold=True)
        self.vignette   = self._make_vignette()
        self.glitch_off = 0
        self.glitch_t   = 0
        self.flash      = pygame.Surface((SW,SH),pygame.SRCALPHA)
        self.mini_scale = 8

    def _make_vignette(self):
        s=pygame.Surface((SW,SH),pygame.SRCALPHA)
        cx,cy=SW//2,SH//2
        for y in range(0,SH,2):
            for x in range(0,SW,2):
                dx=(x-cx)/cx; dy=(y-cy)/cy
                d=min(1.0,(dx**2+dy**2)**0.5)
                a=int(d**2.5*220)
                for ox2 in range(2):
                    for oy2 in range(2):
                        nx2,ny2=x+ox2,y+oy2
                        if nx2<SW and ny2<SH: s.set_at((nx2,ny2),(0,0,0,a))
        return s

    def draw(self, screen, player, enemy, show_map):
        san=player.sanity

        # Glitch at low sanity
        if san<40: self._glitch(screen,san)

        # Vignette
        v=self.vignette.copy()
        ea=int((1.0-san/SAN_MAX)**2*170)
        v.fill((0,0,0,ea),special_flags=pygame.BLEND_RGBA_ADD)
        screen.blit(v,(0,0))

        # Red flash (enemy close)
        if enemy.dist<2.0:
            a=int(130*(1.0-enemy.dist/2.0))
            self.flash.fill((160,0,0,a))
            screen.blit(self.flash,(0,0))

        # Sanity bar
        bw,bh=160,12
        bx,by=SW-bw-12,SH-30
        pygame.draw.rect(screen,(35,8,8),(bx-2,by-2,bw+4,bh+4))
        fw=int(bw*san/SAN_MAX)
        col=(20,180,20) if san>60 else (200,155,0) if san>30 else (200,18,18)
        pygame.draw.rect(screen,col,(bx,by,fw,bh))
        lbl=self.f_sm.render("SANITY",True,(150,130,130))
        screen.blit(lbl,(bx,by-16))

        # Enemy state
        sc={"IDLE":(70,70,70),"PATROL":(70,130,70),
            "HUNT":(210,80,15),"AMBUSH":(230,0,0)}.get(enemy.state,(200,200,200))
        st=self.f_sm.render(f"◆ {enemy.state}",True,sc)
        screen.blit(st,(12,SH-26))

        # Controls hint
        hint=self.f_sm.render("WASD/Arrows=move  Q/E=strafe  M=map",True,(40,35,35))
        screen.blit(hint,(SW//2-hint.get_width()//2, SH-20))

        # Floating whispers at very low sanity
        if san<22 and random.random()<0.04:
            msg=random.choice(self.WHISPERS)
            t=self.f_sm.render(msg,True,(180,0,0))
            t.set_alpha(random.randint(50,160))
            screen.blit(t,(random.randint(80,SW-200),random.randint(60,SH-120)))

        # Mini-map
        if show_map: self._minimap(screen,player,enemy)

    def _glitch(self, screen, san):
        self.glitch_t-=1
        if self.glitch_t<=0:
            self.glitch_off=random.randint(-18,18)
            self.glitch_t=random.randint(1,5)
        bands=int((1.0-san/40)*5)+1
        for _ in range(bands):
            y=random.randint(0,SH-8)
            h=random.randint(2,10)
            h=min(h,SH-y)
            if h<=0: continue
            try:
                sub=screen.subsurface((0,y,SW,h)).copy()
                ox=random.randint(-abs(self.glitch_off),abs(self.glitch_off)) if self.glitch_off!=0 else 0
                screen.blit(sub,(ox,y))
            except: pass

    def _minimap(self, screen, player, enemy):
        ms=self.mini_scale
        ox,oy=10,10
        bg=pygame.Surface((MAP_W*ms,MAP_H*ms),pygame.SRCALPHA)
        bg.fill((0,0,0,155))
        screen.blit(bg,(ox,oy))
        for r in range(MAP_H):
            for c in range(MAP_W):
                v=RAW_MAP[r][c]
                col=(75,55,55) if v==WALL else (55,55,22) if v==LIGHT else (22,0,22) if v==DARK else (18,18,18)
                pygame.draw.rect(screen,col,(ox+c*ms,oy+r*ms,ms-1,ms-1))
        # Player
        pygame.draw.circle(screen,(80,220,80),(int(ox+player.x*ms),int(oy+player.y*ms)),3)
        # Enemy (always shown on map for debugging)
        pygame.draw.circle(screen,(220,30,30),(int(ox+enemy.x*ms),int(oy+enemy.y*ms)),3)

    def draw_title(self, screen, frame):
        screen.fill((0,0,0))
        a=min(255,frame*4)
        t=self.f_huge.render("Echoes in the Walls",True,(150,25,25))
        t.set_alpha(a)
        s=self.f_med.render("Something waits in the dark.",True,(80,55,55))
        s.set_alpha(max(0,a-70))
        go=self.f_sm.render("Press SPACE to enter",True,(90,70,70))
        go.set_alpha(max(0,a-130))
        screen.blit(t,(SW//2-t.get_width()//2,SH//2-90))
        screen.blit(s,(SW//2-s.get_width()//2,SH//2+10))
        screen.blit(go,(SW//2-go.get_width()//2,SH//2+65))

    def draw_death(self, screen):
        screen.fill((0,0,0))
        t=self.f_huge.render("YOU DIED",True,(200,0,0))
        s=self.f_med.render("It found you in the dark.",True,(110,75,75))
        g=self.f_sm.render("R = restart      ESC = quit",True,(70,55,55))
        screen.blit(t,(SW//2-t.get_width()//2,SH//2-85))
        screen.blit(s,(SW//2-s.get_width()//2,SH//2+8))
        screen.blit(g,(SW//2-g.get_width()//2,SH//2+58))

# ═══════════════════════════════════════════════════════════════
# MAIN GAME
# ═══════════════════════════════════════════════════════════════
class Game:
    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((SW,SH))
        pygame.display.set_caption("Echoes in the Walls")
        self.clock  = pygame.time.Clock()
        pygame.mouse.set_visible(False)
        self._make()
        self.state       = "TITLE"   # TITLE PLAYING DEAD
        self.title_frame = 0
        self.show_map    = True

    def _make(self):
        self.player  = Player()
        self.enemy   = Enemy()
        self.rc      = Raycaster(self.screen)
        self.sprite  = EnemySprite()
        self.sounds  = SoundMgr()
        self.hud     = HUD()

    def run(self):
        while True:
            self.clock.tick(FPS)
            self._events()
            if   self.state=="TITLE":   self._title_loop()
            elif self.state=="PLAYING": self._play_loop()
            elif self.state=="DEAD":    self._dead_loop()
            pygame.display.flip()

    def _events(self):
        for ev in pygame.event.get():
            if ev.type==pygame.QUIT: pygame.quit(); sys.exit()
            if ev.type==pygame.KEYDOWN:
                if ev.key==pygame.K_ESCAPE: pygame.quit(); sys.exit()
                if ev.key==pygame.K_SPACE and self.state=="TITLE":
                    self.state="PLAYING"
                if ev.key==pygame.K_m: self.show_map=not self.show_map
                if ev.key==pygame.K_r and self.state=="DEAD":
                    self._make(); self.state="PLAYING"

    def _title_loop(self):
        self.title_frame+=1
        self.hud.draw_title(self.screen,self.title_frame)

    def _play_loop(self):
        keys=pygame.key.get_pressed()
        p,e,snd=self.player,self.enemy,self.sounds

        p.handle_input(keys)
        if p.step_beat(): snd.play_footstep()
        e.update(p.x, p.y)
        p.update_sanity(e.visible_to_player)
        snd.update(p,e)

        if e.is_lethal():
            self.state="DEAD"; return

        # Draw
        self.rc.render(p.x,p.y,p.angle,p.sanity,snd.flicker)
        self.sprite.draw(self.screen,p.x,p.y,p.angle,e,self.rc.zbuf)
        self.hud.draw(self.screen,p,e,self.show_map)

    def _dead_loop(self):
        self.hud.draw_death(self.screen)

# ═══════════════════════════════════════════════════════════════
if __name__=="__main__":
    Game().run()
