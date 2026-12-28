// Capa vertical (1080x1920) do Short da Estatua.  Uso: true 
#include "estatua.h"
// titulo letra a letra, com espaco entre elas para o contorno nao entupir
static void titulo(Canvas& c, const string& s, float x, float y, float px, float r, Col k, Col luz) { c.save(); c.translate(x, y); c.rotate(r); auto& F = lilita(); float gap = px * .055f, W = -gap; for (char h : s) W += F.width(string(1, h), px) + gap; Path all; float q = -W / 2; for (char h : s) { all.add(F.outline(string(1, h), q, px * .35f, px)); q += F.width(string(1, h), px) + gap; } c.save(); c.translate(0, px * .09f); c.stroke(all, px * .20f, INK); c.restore(); c.stroke(all, px * .20f, INK); c.fill(all, k); c.clip(all, [&] { c.fill(rect(-W, -px, 2 * W, px * .93f), luz); }); c.restore(); }
static void capa(Canvas& c, float) {
  raios(c, 560, 1000, Col("#FFE85C"), Col("#E8304F"), .1f); c.sheet(.7f, 90, ADD, [&] { c.fill(circle(560, 1000, 420), Col("#FFE27A")); });
  const Col T("#8A4A24"); float X = 610, Y = 2246, s = 1.42f; auto est = [&](Col k) { estatua(c, X, Y, s, -1, k, SUSTO, .75f); };
  est(VERDE);  // nariz e bochecha ja pintados, escorrendo
  Path f; for (int i = 0; i < 40; i++) { float a = TAU * i / 40, R = 168 + 16 * std::sin(a * 5 + 1); f.line(418 + R * 1.05f * std::cos(a), 1274 + R * .92f * std::sin(a)); } f.close(); for (int i = 0; i < 4; i++) f.add(rrect(395 + i * 46, 1314, 32, 110 + 90 * hash(i, 12), 16)); c.clip(f, [&] { est(T); });
  c.save(); c.translate(262, 1400); c.rotate(-2.42f); rolo(c, 0, 0, 470, T, 1.f); c.restore();
  for (int i = 0; i < 9; i++) ink(c, circle(40 + 270 * hash(i, 3), 900 + 34 * i + 60 * hash(i, 5) - (i > 5 ? 130 : 0), 10 + 20 * hash(i, 4)), T, 9);
  titulo(c, "QUASE", 540, 325, 190, -.03f, Col("#FFFFFF"), Col("#FFFFFF")); titulo(c, "PINTARAM!", 540, 525, 164, -.03f, Col("#FFC400"), Col("#FFE92E"));
}
int main(int n, char** v) { return makeVideo(n > 3 ? v[3] : "capa.mp4", 1080, 1920, 30, n > 1 ? atof(v[1]) : 1, capa, "", 4, 0); }
