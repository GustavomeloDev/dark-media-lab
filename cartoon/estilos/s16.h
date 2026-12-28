// Style 16: stained glass window. The glass is cut once (static), every frame only moves the light.
namespace s16 {
const int W = 1920, H = 1080; const float L = 230, R = 1690, B = 735, SPR = 262, FLOOR = 800;      // window left, right, bottom, where the arch starts, floor line

// a point on the window outline; ins = distance inwards. part 0 left side, 1 arch, 2 right side, 3 bottom
inline V2 edge(int part, float u, float ins) { float l = L + ins, r = R - ins, b = B - ins, rx = (r - l) / 2, ry = 226 - ins;
  if (part == 0) return {l, mix(b, SPR, u)}; if (part == 1) return {960 - rx * std::cos(PI * u), SPR - ry * std::sin(PI * u)}; if (part == 2) return {r, mix(SPR, b, u)}; return {mix(r, l, u), b}; }
inline Path outline(float ins) { Path p; const int n[4] = {1, 90, 1, 1}; for (int s = 0; s < 4; s++) for (int i = 0; i < n[s]; i++) { V2 v = edge(s, i / (float)n[s], ins); p.line(v.x, v.y); } return p.close(); }

struct Window {
  vector<Col> glass; vector<float> lead, shine, ox, oy, in, wall; vector<uint16_t> id; vector<float> lamp;   // lamp: 0 normal glass, 1 a lit house window, 2 a star
  Canvas c{W, H};
  void cut(const Path& p, Col col, float leadW, float kind = 0) {                                           // one piece of glass with lead around it
    int n = (int)lamp.size(); lamp.push_back(kind); float v = .82f + .36f * hash((float)n, 3); col = col * v;
    c.cover(p, Mat(), [&](int x, int y, float k) { size_t i = (size_t)y * W + x; glass[i] = mix(glass[i], col, k); lead[i] *= 1 - k; if (k > .5f) id[i] = (uint16_t)n; });
    c.cover(Canvas::outlineOf(p, leadW), Mat(), [&](int x, int y, float k) { float& l = lead[(size_t)y * W + x]; l = std::max(l, k); }); }
  void house(float x, float w, float top, int roof, Col col, int s, bool near_) {
    float base = 672, lw = near_ ? 8.f : 6.f, m = x + w / 2; Col rc = near_ ? (s % 2 ? Col("#E89A1C") : Col("#B3122B")) : col * 1.35f;
    if (roof == 1) cut(poly({{x - 6, top}, {m, top - 62}, {x + w + 6, top}}), rc, lw);
    if (roof == 2) { Path d; for (int i = 0; i <= 16; i++) d.line(m - w * .42f * std::cos(PI * i / 16), top - 52 * std::sin(PI * i / 16)); cut(d.close(), rc, lw); cut(poly({{m - 7, top - 50}, {m, top - 92}, {m + 7, top - 50}}), "#F2B233", 5); }
    if (roof == 3) { cut(rect(x + w * .2f, top - 40, w * .6f, 40), col * 1.2f, lw); cut(poly({{m - 17, top - 40}, {m, top - 128}, {m + 17, top - 40}}), rc, lw - 1); }
    float y = top; for (int j = 0; y < base; j++) { float h = near_ ? 84.f : 60 + 50 * hash((float)s, (float)j); float y2 = base - y - h < 40 ? base : y + h; cut(rect(x, y, w, y2 - y), mix(col, col * 1.5f, hash((float)j, (float)s)), lw); y = y2; }
    if (!near_) return; int nx = (int)(w / 40); float gx = w / nx; for (int j = 0; top + 16 + j * 42 < 625; j++) for (int i = 0; i < nx; i++) { float a = x + gx * (i + .5f) - 10, b = top + 16 + j * 42, q = hash(s * 7.f + i, j + 2.f);
      if (q > .3f) cut(rect(a, b, 20, 24), q > .75f ? Col("#FFD873") : Col("#F5A623"), 5, 1); else cut(rect(a, b, 20, 24), "#1B4FA8", 5); } }
  Window() { size_t n = (size_t)W * H; glass.assign(n, Col(0, 0, 0)); lead.assign(n, 1); shine.assign(n, 0); ox = oy = in = wall = shine; id.assign(n, 0); lamp.push_back(0);
    // sky: rings of glass around the moon
    const float mx = 1262, my = 218, rad[9] = {74, 118, 186, 276, 385, 520, 690, 900, 1200}; const int seg[8] = {10, 12, 15, 18, 22, 26, 30, 34};
    auto ring = [&](int i, float a) { float r = rad[i] * (1 + (i > 1 ? .035f : 0) * std::sin(3 * a + i * 2.1f)); return V2{mx + r * std::cos(a), my + r * std::sin(a)}; };
    for (int i = 7; i >= 0; i--) for (int j = 0; j < seg[i]; j++) { auto ang = [&](int q) { q = (q + seg[i]) % seg[i]; return (q + .5f * hash((float)i, (float)q)) / seg[i] * TAU; }; float a = ang(j), b = ang(j + 1); if (b < a) b += TAU;
        Path p; for (int q = 0; q <= 8; q++) { V2 v = ring(i, mix(a, b, q / 8.f)); p.line(v.x, v.y); } for (int q = 8; q >= 0; q--) { V2 v = ring(i + 1, mix(a, b, q / 8.f)); p.line(v.x, v.y); }
        V2 mid = ring(i, (a + b) / 2); Col s = mix(Col("#3C86E8"), Col("#0C2A9C"), clamp(i / 5.f)); s = mix(s, Col("#6A1F8F"), .75f * smooth(330, 560, mid.y)); float h = hash(i * 3.f, j + 1.f); if (h > .86f) s = Col("#1C9BC4"); else if (h < .1f) s = Col("#4A2BB0"); if (i == 0) s = j % 2 ? Col("#F6C667") : Col("#7FB4F5"); cut(p.close(), s, 7); }
    for (int j = 0; j < 5; j++) { float a = j * TAU / 5 + .3f, b = a + TAU / 5; Path p; p.line(mx + 6, my - 4); for (int q = 0; q <= 8; q++) p.line(mx + 74 * std::cos(mix(a, b, q / 8.f)), my + 74 * std::sin(mix(a, b, q / 8.f))); cut(p.close(), j % 2 ? Col("#FFE9A8") : Col("#FFD25E"), 6); }
    const float st[9][3] = {{390, 330, 20}, {520, 176, 26}, {655, 330, 16}, {760, 118, 22}, {905, 245, 18}, {1020, 110, 24}, {1080, 372, 18}, {1450, 150, 22}, {1570, 330, 22}}; for (auto& s : st) cut(star(s[0], s[1], s[2], s[2] * .36f, 4), "#FFE28A", 6, 2);
    // far houses, near houses, river
    for (int i = 0; i < 17; i++) house(262 + i * 82.f, 84, 440 + 110 * hash((float)i, 9), i % 3 == 1 ? 3 : i % 3, i % 2 ? Col("#1E5AA8") : Col("#274BB8"), i + 40, false);
    struct N { float x, w, y; int r; const char* c; }; const N nb[12] = {{262, 118, 556, 1, "#A80F28"}, {380, 96, 500, 0, "#1B3FA0"}, {476, 140, 582, 2, "#C4172F"}, {616, 104, 486, 3, "#8E1036"}, {720, 130, 560, 0, "#2156BE"}, {850, 92, 520, 1, "#5A1C86"}, {942, 150, 590, 2, "#B3122B"}, {1092, 110, 486, 3, "#1B3FA0"}, {1202, 128, 566, 0, "#C4172F"}, {1330, 100, 506, 1, "#2156BE"}, {1430, 126, 580, 2, "#A80F28"}, {1556, 104, 516, 0, "#5A1C86"}};
    for (int i = 0; i < 12; i++) house(nb[i].x, nb[i].w, nb[i].y, nb[i].r, nb[i].c, i, true);
    auto wave = [](float x, int r) { return 652 + r * 26 + 7 * std::sin(x * .021f + r * 2); };
    for (int r = 0; r < 3; r++) for (float x = 250, j = 0; x < 1670; j++) { float w = 60 + 80 * hash(r + 1.f, j), h = hash(j, r + 5.f); Path p; for (int q = 0; q <= 6; q++) p.line(x + w * q / 6, wave(x + w * q / 6, r)); for (int q = 6; q >= 0; q--) p.line(x + w * q / 6, wave(x + w * q / 6, r + 1)); cut(p.close(), h > .8f ? Col("#F0A32A") : h > .68f ? Col("#C4172F") : mix(Col("#1246A8"), Col("#2E8FD0"), h), 7); x += w; }
    // border strip of small pieces
    const int cnt[4] = {6, 24, 6, 20}; int q = 0; const char* bc[4] = {"#B3122B", "#F0A32A", "#B3122B", "#1C49B5"}; for (int s = 0; s < 4; s++) for (int i = 0; i < cnt[s]; i++, q++) { Path p; for (int j = 0; j <= 4; j++) { V2 v = edge(s, (i + j / 4.f) / cnt[s], 4); p.line(v.x, v.y); } for (int j = 4; j >= 0; j--) { V2 v = edge(s, (i + j / 4.f) / cnt[s], 40); p.line(v.x, v.y); } cut(p.close(), bc[q % 4], 8); }
    c.cover(outline(0), Mat(), [&](int x, int y, float k) { in[(size_t)y * W + x] = k; });
    // soft copy of the lead: gives round lead and dirty glass edges
    for (size_t i = 0; i < n; i++) { c.p[i * 4] = c.p[i * 4 + 1] = lead[i]; } c.blur(3); vector<float> so(n); for (size_t i = 0; i < n; i++) so[i] = c.p[i * 4];
    for (int y = 1; y < H - 1; y++) for (int x = 1; x < W - 1; x++) { size_t i = (size_t)y * W + x; if (in[i] <= 0) continue;
        shine[i] = clamp((so[i + 1] - so[i - 1] + so[i + W] - so[i - W]) * 2.2f);
        float s = id[i], a = hash(s, 1) * PI, ca = std::cos(a), sa = std::sin(a), u = x * ca + y * sa + s * 37, v = -x * sa + y * ca; auto hgt = [&](float u, float v) { return fbm(u * .012f, v * .045f, 3); };       // old glass: long streaks, a different way in every piece
        float h = hgt(u, v), hu = hgt(u + 3, v) - h, hv = hgt(u, v + 3) - h; ox[i] = (hu * ca - hv * sa) * 900; oy[i] = (hu * sa + hv * ca) * 900;
        float th = .45f + 1.25f * h + .9f * so[i] + .25f * (noise(x * .35f, y * .35f) - .5f); float bub = noise(x * .11f + s, y * .11f); if (bub > .9f) th -= 2.5f * (bub - .9f);
        Col g = glass[i]; auto P = [&](float z) { return std::pow(clamp(z, .012f, .97f), th); }; glass[i] = Col(P(g.r), P(g.g), P(g.b)); }
    // the stone room
    for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) { size_t i = (size_t)y * W + x; float g = .75f + .5f * fbm(x * .03f, y * .03f, 4), a = 1;
        if (y < FLOOR) { float rx = (x - 960) / 800.f, ry = (y - SPR) / 290.f, rr = std::hypot(rx, ry); bool arch = y < SPR ? rr < 1 : (x > 170 && x < 1750); 
          if (arch) { float q = y < SPR ? std::atan2(-ry, rx) / PI * 22 : (y - SPR) / 76.f, f = std::fabs(fract(q) - .5f); a = 1.25f * (.85f + .3f * hash(std::floor(q), x > 960 ? 2.f : 1.f)) * (f > .475f ? .45f : 1); if (y < SPR && rr > .985f) a *= .5f; if (y >= SPR && (x < 176 || x > 1744)) a *= .5f; if (y > B + 8 && x > 170 && x < 1750) a = y < B + 16 ? .6f : 1.35f; }
          else { float r = std::floor(y / 90.f), q = (x + (int)r % 2 * 95) / 190.f, f = std::fabs(fract(q) - .5f), e = std::fabs(fract(y / 90.f) - .5f); a = (.7f + .35f * hash(std::floor(q), r)) * (f > .488f || e > .475f ? .5f : 1); } a *= y > FLOOR - 8 ? .5f : 1; }
        else { float s = (y - 430) / 370.f, X = (x - 960) / s, D = (1 - 1 / s) * 1500, q = X / 130 + .5f, r = D / 130, f = std::fabs(fract(q) - .5f), e = std::fabs(fract(r) - .5f); g = .75f + .5f * fbm(X * .03f, D * .03f, 4); a = (((int)std::floor(q) + (int)std::floor(r)) & 1 ? .8f : 1.15f) * (f > .485f || e > .48f ? .5f : 1); }
        wall[i] = g * a; } } };

inline V2 flight(float t) { return {262 + 34.6f * t + 14 * std::sin(t * .9f), 268 + 46 * std::sin(t * .8f + .6f)}; }

inline void style(Canvas& c, float t, float k) {
  static const Window g; static const Path hole = outline(40);
  const float sx = 170 + 39.5f * t, sy = 330 - 110 * std::sin(PI * t / 40);                                   // the sun walks behind the window
  auto light = [&](float x, float y) { float dx = x - sx, dy = y - sy, d = dx * dx + dy * dy; float cl = .5f + .5f * std::sin(x * .006f - t * .7f + 1.4f * std::sin(y * .011f + t * .3f));
    return mix(.34f, .17f, k) + .12f * cl + (1 - k) * .16f * std::exp(-d / 500000) + k * (.16f * cl * std::exp(-d / 900000) + 1.75f * std::exp(-d / 170000) + 3.4f * std::exp(-d / 22000)); };
  auto tone = [](Col q, float l, float white = .30f) { l *= 1.75f; float m = std::max(q.r, std::max(q.g, q.b)) * l + 1e-5f, v = (1 - std::exp(-m)) / m * l, w = white * smooth(1.6f, 6.5f, m);     // compress all three channels together: bright ruby stays ruby
    return Col(mix(q.r * v, 1, w), mix(q.g * v, 1, w * .92f), mix(q.b * v, 1, w * .75f)); };
  vector<float> lamp(g.lamp.size()); for (size_t i = 0; i < lamp.size(); i++) { float ph = hash((float)i, 8) * TAU; lamp[i] = g.lamp[i] == 1 ? 1.35f + .3f * std::sin(t * (.6f + hash((float)i, 4)) + ph) : g.lamp[i] == 2 ? 1.4f + .6f * std::sin(t * 1.8f + ph) : 1 + .06f * std::sin(t * .5f + ph); }
  // 1. sunlight through the glass
  for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) { size_t i = (size_t)y * W + x; if (g.in[i] <= 0) continue; float* q = &c.p[i * 4]; Col o = tone(g.glass[i], light(x + g.ox[i], y + g.oy[i]) * lamp[g.id[i]]); float l = g.lead[i], s = .02f + .13f * g.shine[i]; q[0] = mix(o.r, s, l); q[1] = mix(o.g, s, l); q[2] = mix(o.b, s * 1.15f, l); }
  // 2. the plane, cut from ruby glass, and its amber trail
  c.clip(hole, [&] {
    auto pane = [&](const Path& p, Col col, float lw, float lift, bool ruby = false) { Mat m = c.m; c.fill(p, Paint([&, m](float u, float v) { V2 s = m({u, v}); float n = fbm(u * .02f + 9, v * .07f + 4, 3), th = .5f + 1.1f * n; Col q(std::pow(col.r, th), std::pow(col.g, th), std::pow(col.b, th)); return tone(q, light(s.x + (n - .5f) * 90, s.y) * lift, ruby ? .04f : .30f); })); c.stroke(p, lw, Col(.02f, .02f, .025f)); };
    V2 p = flight(t), d = flight(t + .05f) - flight(t - .05f); const float turn = clamp(d.y * 10 / 130, -.4f, .4f);
    // the trail: one curved ribbon of amber pieces. It leaves the tail in the plane's direction, then hangs down in one bow
    auto ribbon = [&](float x) { float back = p.x - x, y = p.y - 10 - std::tan(turn) * 150 * (1 - std::exp(-back / 150)); float q = back / 490; return V2{x, mix(y, 268, .45f * smooth(60, 520, back)) + 88 * q * q}; };
    for (int j = 0; j < 16; j++) { float x1 = (std::floor(p.x / 34) - j) * 34, back = p.x - x1, r = 12 * (1 - .6f * clamp((back - 90) / 400)) * (1 - smooth(440, 490, back)); if (r < 2.5f) continue; Path q; V2 e[5], n[5]; for (int i = 0; i < 5; i++) { float x = x1 - 34 + 8.5f * i; e[i] = ribbon(x); V2 g2 = ribbon(x + 2) - ribbon(x - 2); float l = len(g2); n[i] = {-g2.y / l * r, g2.x / l * r}; }
      for (int i = 0; i < 5; i++) q.line(e[i].x + n[i].x, e[i].y + n[i].y); for (int i = 4; i >= 0; i--) q.line(e[i].x - n[i].x, e[i].y - n[i].y); pane(q.close(), "#FFB01F", 5, 1.5f); }
    c.at(p.x, p.y, 1.2f, turn, [&] {
      pane(poly({{128, 0}, {-74, -6}, {-62, 58}}), "#5E0714", 9, .42f, true);
      pane(poly({{128, 0}, {-104, -80}, {-70, -8}}), "#A80A22", 9, .55f, true);
      pane(poly({{128, 0}, {-70, -8}, {-132, 24}}), "#D01030", 9, .85f, true); c.stroke(line(-4, -45, 10, -6), 5, Col(.02f, .02f, .025f)); c.stroke(line(-20, -6, -28, 15), 5, Col(.02f, .02f, .025f)); }); });
  // 3. a quarter-size copy of the bright window: this is the light that enters the room
  const int w = W / 4, h = H / 4; Canvas s0(w, h); for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) { float a[3] = {0, 0, 0}; for (int j = 0; j < 4; j++) for (int i = 0; i < 4; i++) { size_t z = (size_t)(y * 4 + j) * W + x * 4 + i; for (int q = 0; q < 3; q++) a[q] += c.p[z * 4 + q] * g.in[z]; } for (int q = 0; q < 3; q++) s0.p[((size_t)y * w + x) * 4 + q] = a[q] / 16; }
  Canvas s1 = s0, s2 = s0, ray(w, h); s0.blur(1); s1.blur(4); s2.blur(18);
  auto get = [&](const Canvas& s, float x, float y) { x = x / 4 - .5f; y = y / 4 - .5f; if (x < 0 || y < 0 || x >= w - 1 || y >= h - 1) return Col(0, 0, 0); int i = (int)x, j = (int)y; float u = x - i, v = y - j; const float* a = &s.p[((size_t)j * w + i) * 4]; const float* b = a + w * 4; auto f = [&](int q) { return mix(mix(a[q], a[q + 4], u), mix(b[q], b[q + 4], u), v); }; return Col(f(0), f(1), f(2)); };
  if (k > 0) for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) { V2 p{x * 4 + 2.f, y * 4 + 2.f}, d = V2{sx, sy} - p; float r = 0, gg = 0, b = 0, f = 1; for (int i = 1; i <= 26; i++) { Col q = get(s1, p.x + d.x * i * .032f, p.y + d.y * i * .032f); r += q.r * f; gg += q.g * f; b += q.b * f; f *= .95f; } float* q = &ray.p[((size_t)y * w + x) * 4]; q[0] = r / 14; q[1] = gg / 14; q[2] = b / 14; }
  // beams in the dusty air: shafts fan out from the sun, pick up the colour of the glass they cross and end on the floor
  const float cot = .82f, lean = (960 - sx) / 1600; Canvas beam(w, h); const float ox = sx, oy = sy - 330;
  if (k > 0) for (int y = 40; y < h; y++) for (int x = 0; x < w; x++) { float X = x * 4 + 2.f, Y = y * 4 + 2.f, dy = Y - oy, a = (X - ox) / dy, env = std::exp(-a * a * 2.6f) * smooth(sy - 20, sy + 330, Y) * (1 - smooth(900, 1060, Y)), foot = ox + a * (B - oy); env *= smooth(L - 20, L + 70, foot) * (1 - smooth(R - 70, R + 20, foot)); if (env < .01f) continue;
      float n = .6f * noise(a * 9 + 40 + t * .10f, 3) + .4f * noise(a * 21 + 90 - t * .13f, 8), g2 = smooth(.40f, .66f, n) * env; Col u = get(s2, ox + a * (420 - oy), 420), v = get(s2, ox + a * (620 - oy), 620); float q[3] = {u.r + v.r, u.g + v.g, u.b + v.b}, m = std::max(q[0], std::max(q[1], q[2])) + .15f;
      float e = g2 * smooth(0, .5f, m) * mix(.30f, .52f, smooth(480, 780, Y)) * (.45f + 1.1f * fbm(X * .006f - t * .12f, Y * .008f + t * .07f, 3)); float* o = &beam.p[((size_t)y * w + x) * 4]; o[0] = e * mix(q[0] / m, 1, .5f); o[1] = e * mix(q[1] / m, .86f, .5f); o[2] = e * mix(q[2] / m, .62f, .5f); }
  // 4. the stone room, coloured light on the floor, shafts in the air, glow
  for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) { size_t i = (size_t)y * W + x; float* q = &c.p[i * 4]; float in = g.in[i]; Col sp = get(s2, x + .5f, y + .5f);
      if (in < 1) { float a = g.wall[i]; Col o(.085f * a, .09f * a, .115f * a); 
        if (y >= FLOOR) { float s = (y - 430) / 370.f, X = (x - 960) / s, D = (1 - 1 / s) * 1500, wy = FLOOR - D / cot, wx = 960 + X - D * lean; Col f = mix(get(s0, wx, wy), get(s1, wx, wy), .15f + .5f * clamp(D / 650)), m = get(s1, x, 2 * FLOOR - y - 6); float px = (wx - sx) / 430, e = k * (.55f + 1.0f * std::exp(-px * px)) * a;                 // the bright pool walks with the sun 
          o = Col(o.r + f.r * e + m.r * .08f, o.g + f.g * e + m.g * .08f, o.b + f.b * e + m.b * .08f); }
        float e = (.25f + 1.1f * k) * a; o.r += sp.r * e; o.g += sp.g * e; o.b += sp.b * e; for (int z = 0; z < 3; z++) q[z] = mix(z == 0 ? o.r : z == 1 ? o.g : o.b, q[z], in); }
      if (k > 0) { Col r = get(ray, x + .5f, y + .5f), b = get(s1, x + .5f, y + .5f); float e = k * (in > .5f ? .05f : .34f), v = k * .15f; q[0] += r.r * e + b.r * v; q[1] += r.g * e + b.g * v; q[2] += r.b * e + b.b * v; Col m = get(beam, x + .5f, y + .5f); q[0] += m.r * k * (1 - clamp(q[0])); q[1] += m.g * k * (1 - clamp(q[1])); q[2] += m.b * k * (1 - clamp(q[2])); } q[3] = 1; }
  // 5. dust floating in the coloured light
  for (int i = 0; i < 70; i++) { float x = fract(hash((float)i, 1) + t * .006f * (hash((float)i, 2) + .4f)) * W, y = 420 + 640 * fract(hash((float)i, 3) - t * .012f * (hash((float)i, 4) + .3f)), r = 1.2f + 2.2f * hash((float)i, 5); Col q = get(ray, x, y); float m = .5f + .5f * std::sin(t * 1.3f + i); Col d(q.r * 1.6f + .1f, q.g * 1.6f + .1f, q.b * 1.6f + .1f); c.blend = ADD; c.fill(circle(x, y, r), d.alpha(k * m * .8f)); c.blend = NORMAL; }
  for (int i = 0; i < 150; i++) { float x = fract(hash((float)i, 21) + .012f * std::sin(t * .3f + i)) * W, y = 330 + 700 * fract(hash((float)i, 23) + t * .008f * (hash((float)i, 24) + .3f)); Col q = get(beam, x, y); c.blend = ADD; c.fill(circle(x, y, 1 + 1.8f * hash((float)i, 25)), Col(q.r * 2.2f, q.g * 2.2f, q.b * 2.2f, k * (.55f + .45f * std::sin(t * 1.1f + i * 2)))); c.blend = NORMAL; }
  c.vignette(.45f); c.grain(.02f, t);
}
}
