// Mostra um dos estilos de exemplo em pe (1080x1920), sem som. Adaptado do style.cpp do AnyStyle (AIVZA, MIT).
// Uso: SAIDA_DEMO=x.mp4 ./demo [segundos] [inicio]     STILL="4 12" gera so imagens
// Os exemplos foram desenhados deitados. Tres jeitos de por em pe, conforme o estilo:
//   0 cabe direto   1 aproxima o desenho, sem perder nitidez   2 recorta o meio do quadro e amplia (um pouco menos nitido)
#include "anystyle.h"
#define STR2(x) #x
#define STR(x) STR2(x)
#define INC(n) STR(s##n.h)
#define INC2(n) INC(n)
#include INC2(STYLE_NR)
#define CAT2(a, b) a##b
#define CAT(a, b) CAT2(a, b)
static int modo() { string n = STR(STYLE_NR); for (const char* a : {"08", "09", "12", "13"}) if (n == a) return 0; for (const char* a : {"01", "02", "04", "11"}) if (n == a) return 1; return 2; }
static void empe(Canvas& c, float t) {
  static const int m = modo(); static const bool pixel = string(STR(STYLE_NR)) == "07"; const float z = 1920 / 1080.f;
  if (m == 0) { CAT(s, STYLE_NR)::style(c, t, 1); return; }
  if (m == 1) { c.save(); c.translate(540 - 960 * z, 0); c.scale(z); CAT(s, STYLE_NR)::style(c, t, 1); c.restore(); return; }
  Canvas o(1920, 1080); o.clear({0, 0, 0, 1}); CAT(s, STYLE_NR)::style(o, t, 1);
  for (int y = 0; y < 1920; y++) for (int x = 0; x < 1080; x++) {
    float u = 960 + (x + .5f - 540) / z - .5f, v = (y + .5f) / z - .5f; if (pixel) { u = std::round(u); v = std::round(v); }
    int a = std::clamp((int)std::floor(u), 0, 1918), b = std::clamp((int)std::floor(v), 0, 1078); float f = std::clamp(u - a, 0.f, 1.f), g = std::clamp(v - b, 0.f, 1.f);
    for (int k = 0; k < 4; k++) { auto p = [&](int i, int j) { return o.p[((size_t)j * 1920 + i) * 4 + k]; }; c.p[((size_t)y * 1080 + x) * 4 + k] = (p(a, b) * (1 - f) + p(a + 1, b) * f) * (1 - g) + (p(a, b + 1) * (1 - f) + p(a + 1, b + 1) * f) * g; } }
}
int main(int n, char** v) { const char* s = std::getenv("SAIDA_DEMO"); return makeVideo(s ? s : "estilo.mp4", 1080, 1920, 30, n > 1 ? (float)atof(v[1]) : 6, empe, "", 4, n > 2 ? (float)atof(v[2]) : 0); }
