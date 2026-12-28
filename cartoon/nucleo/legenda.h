// Ajudas para filmes com legenda propria. Inclua depois de definir FIM.
#pragma once
#include "desenho.h"
#include "legendas.h"
// legenda do momento, ja quebrada em ate 2 linhas
inline const Leg* agora(float t) { for (auto& l : LEG) { if (t < l.a - .02f || t >= l.b + .1f) continue; if (&l + 1 < std::end(LEG) && t >= (&l + 1)->a - .02f) continue; return &l; } return nullptr; }
inline vector<string> linhas(const Font& F, const string& s, float px, float W) { if (F.width(s, px) <= W) return {s}; size_t b = 0; float bd = 1e9f; for (size_t i = 1; i < s.size(); i++) if (s[i] == ' ') { float d = std::fabs(F.width(s.substr(0, i), px) - F.width(s.substr(i + 1), px)); if (d < bd) { bd = d; b = i; } } return {s.substr(0, b), s.substr(b + 1)}; }
inline int rodar(int n, char** v, const char* nome, const Draw& f) { float d = n > 1 ? atof(v[1]) : FIM, s = n > 2 ? atof(v[2]) : 0; const char* som = std::getenv("SOM"); return makeVideo(n > 3 ? v[3] : nome, 1080, 1920, 30, d, f, som ? string("-i ") + som + " -c:a aac -b:a 192k" : "", 4, s); }
