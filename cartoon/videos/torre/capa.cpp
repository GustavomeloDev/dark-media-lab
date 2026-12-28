// Capa vertical (1080x1920) do Short da Torre Eiffel.  Uso: true 
#include "anystyle.h"
#include "desenho.h"
// titulo letra a letra, com espaco entre elas para o contorno nao entupir
static void titulo(Canvas& c, const string& s, float x, float y, float px, float r, Col k, Col luz) { c.save(); c.translate(x, y); c.rotate(r); auto& F = lilita(); float gap = px * .055f, W = -gap; for (char h : s) W += F.width(string(1, h), px) + gap; Path all; float q = -W / 2; for (char h : s) { all.add(F.outline(string(1, h), q, px * .35f, px)); q += F.width(string(1, h), px) + gap; } c.save(); c.translate(0, px * .09f); c.stroke(all, px * .20f, INK); c.restore(); c.stroke(all, px * .20f, INK); c.fill(all, k); c.clip(all, [&] { c.fill(rect(-W, -px, 2 * W, px * .93f), luz); }); c.restore(); }
static void moeda(Canvas& c, float x, float y, float s, float r) { c.save(); c.translate(x, y); c.rotate(r); c.scale(s); ink(c, ellipse(0, 0, 44, 48), Col("#FFD23F"), 10); c.stroke(ellipse(0, 0, 29, 33), 6, Col("#D9982B")); c.restore(); }
static void capa(Canvas& c, float) {
  raios(c, 790, 820, Col("#FFE65A"), Col("#EE3322"), .1f); c.translate(0, 100);
  c.sheet(.8f, 90, ADD, [&] { c.fill(ellipse(790, 850, 210, 420), Col("#FFE98A")); });
  struct D { float x, y, s, r; } n[] = {{64, 800, 1.15f, -.5f}, {1000, 610, 1.3f, .5f}, {590, 655, .9f, .35f}, {1010, 1010, 1.15f, -.4f}, {985, 1640, 1.5f, .3f}, {50, 1090, 1.1f, .6f}, {620, 1700, 1.3f, -.35f}}; for (auto& d : n) nota(c, d.x, d.y, d.s, d.r);
  for (auto& d : {D{925, 760, 1.f, .3f}, D{1015, 1240, 1.15f, -.2f}, D{1010, 330, .85f, .2f}, D{860, 1760, 1.3f, .2f}}) moeda(c, d.x, d.y, d.s, d.r);
  // corpo
  Look L = lustig(); c.stroke(line(230, 2500, 270, 1560), 540, INK); c.stroke(line(230, 2500, 270, 1560), 512, L.shirt);
  c.fill(poly({{250, 1310}, {450, 1318}, {370, 1800}}), Col("#FFFFFF")); c.stroke(poly({{250, 1310}, {370, 1800}, {450, 1318}}), 13, INK);
  // torre como trofeu
  float tx = 795, ty = 1352, th = 960; auto silh = [&](float g, Col k) { Path s; for (int i = 0; i <= 30; i++) { float u = i / 30.f; s.line(tx - (meia(u) + .012f) * th, ty - u * th); } for (int i = 30; i >= 0; i--) { float u = i / 30.f; s.line(tx + (meia(u) + .012f) * th, ty - u * th); } s.close(); c.stroke(s, g, k); c.fill(s, k); }; silh(66, INK); silh(44, Col("#FFFFFF")); torre(c, tx, ty, th, Col("#D98F4E"), 0, 10);
  // braco, base de pedra e mao segurando
  limb(c, {330, 1690}, {600, 1850}, {770, 1560}, 150, L.shirt); c.fill(circle(318, 1690, 82), L.shirt); ink(c, poly({{690, 1530}, {860, 1530}, {850, 1602}, {700, 1602}}), Col("#FFFFFF"), 13);
  ink(c, rrect(664, 1400, 262, 150, 62), L.skin, 13); ink(c, rrect(585, 1346, 420, 74, 16), Col("#E9DECB"), 14); c.fill(rect(600, 1394, 390, 18), Col("#C9B9A0"));
  ink(c, rrect(634, 1360, 62, 138, 31), L.skin, 12); c.fill(rrect(652, 1430, 60, 80, 20), L.skin); for (int i = 0; i < 4; i++) ink(c, rrect(726 + i * 54, 1366 + (i == 3 ? 8 : 0), 56, 104, 28), L.skin, 11);
  // cabeca
  c.save(); c.translate(300, 1085); c.rotate(-.06f); c.scale(2.62f); cabeca(c, L, FELIZ, .5f); c.restore();
  ink(c, poly({{362, 1408}, {236, 1334}, {236, 1482}}), L.gravata, 13); ink(c, poly({{362, 1408}, {488, 1334}, {488, 1482}}), L.gravata, 13); ink(c, circle(362, 1408, 30), L.gravata, 11);
  ink(c, star(530, 968, 74, 17, 4), Col("#FFFFFF"), 9);
  // carimbo
  c.save(); c.translate(792, 792); c.rotate(-.11f); float w = lilita().width("VENDIDA!", 108) / 2 + 34; c.fill(rrect(-w + 8, -72, 2 * w, 168, 24), INK); ink(c, rrect(-w, -84, 2 * w, 164, 24), Col("#E5262B"), 15); c.stroke(rrect(-w + 16, -68, 2 * w - 32, 132, 14), 6, Col("#FFFFFF")); c.text(lilita(), "VENDIDA!", 0, 38, 108, Col("#FFFFFF")); c.restore();
  titulo(c, "ELE VENDEU", 540, 222, 170, -.03f, Col("#FFFFFF"), Col("#FFFFFF")); titulo(c, "ISSO?!", 362, 462, 186, -.03f, Col("#FFC400"), Col("#FFE92E"));
}
int main(int n, char** v) { return makeVideo(n > 3 ? v[3] : "capa.mp4", 1080, 1920, 30, n > 1 ? atof(v[1]) : 1, capa, "", 4, 0); }
