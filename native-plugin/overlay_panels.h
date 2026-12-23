// tbc (from the 007 port's, 24 Dec): the FPS overlay and the achievement pop-up as pictures (until then the present
// shader drew them itself in pixel fonts). Drawn on the CPU with a real font at the size the output needs, a few times a second (the overlay) or
// once (a pop-up); the present pass lays them over the frame (native patch 0045). Sizes are in units of a 1440-line
// picture, scaled by its height.
//
// Pictures are RGBA8 with the colour already multiplied by the opacity.
#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <map>
#include <string>
#include <tuple>
#include <utility>
#include <vector>

#define STBTT_STATIC
#define STB_TRUETYPE_IMPLEMENTATION
#if defined(__clang__)
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wunused-function"
#endif
#include <imstb_truetype.h>
#if defined(__clang__)
#pragma clang diagnostic pop
#endif

#include "overlay_font.h"

namespace tbc::overlay {

struct Picture {
  int width = 0, height = 0;
  std::vector<uint32_t> pixels;
};

struct Rgb {
  uint8_t r, g, b;
};
constexpr Rgb kWhite{240, 243, 247}, kGrey{150, 158, 170}, kPanel{13, 16, 22}, kGood{120, 219, 120},
    kFair{235, 199, 89}, kPoor{235, 89, 89}, kScore{240, 160, 10};

enum Weight { kRegularWeight, kSemiBoldWeight };

class Painter {
 public:
  // The scale for a picture this many lines high; not below 0.7 (a 1000-line one), so small windows can be read.
  static float ScaleFor(uint32_t height) { return std::max(0.7f, float(height) / 1440.0f); }

  void Begin(float scale, float width, float height) {
    scale_ = scale;
    out_.width = std::max(1, int(std::lround(width * scale)));
    out_.height = std::max(1, int(std::lround(height * scale)));
    out_.pixels.assign(size_t(out_.width) * out_.height, 0);
  }
  Picture&& Finish() { return std::move(out_); }

  // The whole picture as a box with round corners (first).
  void Box(Rgb color, float opacity, float radius) {
    const float r = radius * scale_, w = float(out_.width), h = float(out_.height);
    const int corner = int(std::ceil(r));
    Blend(out_.width / 2, out_.height / 2, color, opacity);
    const uint32_t plain = out_.pixels[size_t(out_.height / 2) * out_.width + out_.width / 2];
    for (int y = 0; y < out_.height; ++y) {
      const bool ends = y < corner || y >= out_.height - corner;
      uint32_t* row = &out_.pixels[size_t(y) * out_.width];
      std::fill(row, row + out_.width, plain);  // drawn first, over nothing
      for (int x = 0; ends && x < out_.width; ++x) {
        if (x >= corner && x < out_.width - corner) continue;
        row[x] = 0;
        Blend(x, y, color, RoundCover(x + 0.5f, y + 0.5f, 0, 0, w, h, r) * opacity);
      }
    }
  }

  // Text on a baseline; returns its width. right: x is its right end.
  float Text(float x, float baseline, const std::string& text, Weight weight, float size, Rgb color, bool right = false) {
    const float width = Width(text, weight, size);
    float pen = std::round((right ? x - width : x) * scale_);
    const int line = int(std::lround(baseline * scale_));
    ForGlyphs(text, weight, size, [&](const Glyph& g) {
      const int gx = int(std::lround(pen)) + g.x, gy = line + g.y;
      for (int j = 0; j < g.height; ++j)
        for (int i = 0; i < g.width; ++i)
          if (const uint8_t c = g.cover[size_t(j) * g.width + i]) Blend(gx + i, gy + j, color, c / 255.0f);
      pen += g.advance;
    });
    return width;
  }
  float Width(const std::string& text, Weight weight, float size) {
    float width = 0.0f;
    ForGlyphs(text, weight, size, [&](const Glyph& g) { width += g.advance; });
    return width / scale_;
  }
  // Shortened with "..." to fit.
  std::string Fit(const std::string& text, Weight weight, float size, float width) {
    if (Width(text, weight, size) <= width) return text;
    std::string cut = text;
    while (!cut.empty()) {
      do cut.pop_back();
      while (!cut.empty() && (uint8_t(cut.back()) & 0xC0) == 0x80);  // whole UTF-8 characters
      if (!cut.empty() && uint8_t(cut.back()) >= 0xC0) cut.pop_back();
      if (Width(cut + "\xE2\x80\xA6", weight, size) <= width) break;
    }
    return cut + "\xE2\x80\xA6";
  }

  // A line through the points (x, y pairs), each part in its own colour.
  void Line(const std::vector<std::pair<float, float>>& points, const std::vector<Rgb>& colors, float thickness) {
    const float half = thickness * scale_ / 2.0f;
    // The most of any part, in the rows it can touch: joins aren't drawn twice.
    float low = 1e9f, high = -1e9f;
    for (const auto& p : points) low = std::min(low, p.second * scale_), high = std::max(high, p.second * scale_);
    const int first = std::max(0, int(std::floor(low - half - 1))), last = std::min(out_.height - 1, int(std::ceil(high + half + 1)));
    if (last < first) return;
    std::vector<std::pair<float, Rgb>> cover(size_t(last - first + 1) * out_.width, {0.0f, Rgb{}});
    for (size_t i = 0; i + 1 < points.size(); ++i) {
      const float ax = points[i].first * scale_, ay = points[i].second * scale_;
      const float bx = points[i + 1].first * scale_, by = points[i + 1].second * scale_;
      const float dx = bx - ax, dy = by - ay, length = std::max(dx * dx + dy * dy, 1e-6f);
      const int x0 = std::max(0, int(std::floor(std::min(ax, bx) - half - 1))), x1 = std::min(out_.width - 1, int(std::ceil(std::max(ax, bx) + half + 1)));
      const int y0 = std::max(first, int(std::floor(std::min(ay, by) - half - 1))), y1 = std::min(last, int(std::ceil(std::max(ay, by) + half + 1)));
      for (int y = y0; y <= y1; ++y)
        for (int x = x0; x <= x1; ++x) {
          const float px = x + 0.5f - ax, py = y + 0.5f - ay, t = std::clamp((px * dx + py * dy) / length, 0.0f, 1.0f);
          const float qx = px - t * dx, qy = py - t * dy, c = std::clamp(half + 0.5f - std::sqrt(qx * qx + qy * qy), 0.0f, 1.0f);
          auto& at = cover[size_t(y - first) * out_.width + x];
          if (c > at.first) at = {c, colors[i]};
        }
    }
    for (size_t i = 0; i < cover.size(); ++i)
      if (cover[i].first > 0.0f) Blend(int(i % out_.width), first + int(i / out_.width), cover[i].second, cover[i].first);
  }

  // A square picture (RGBA8, not multiplied) with round corners.
  void Icon(const uint32_t* rgba, int width, int height, float x, float y, float size, float radius) {
    const int left = int(std::lround(x * scale_)), top = int(std::lround(y * scale_)), n = std::max(1, int(std::lround(size * scale_)));
    const float step_x = float(width) / n, step_y = float(height) / n;
    for (int j = 0; j < n; ++j)
      for (int i = 0; i < n; ++i) {
        // The average of what the pixel covers when made smaller, in between its neighbours when made bigger.
        float sum[4] = {};
        const int taps = std::clamp(int(std::ceil(std::max(step_x, step_y))) * 2, 2, 8);
        for (int v = 0; v < taps; ++v)
          for (int u = 0; u < taps; ++u) Sample(rgba, width, height, (i + (u + 0.5f) / taps) * step_x - 0.5f, (j + (v + 0.5f) / taps) * step_y - 0.5f, sum);
        for (float& c : sum) c /= float(taps * taps);
        if (sum[3] <= 0.0f) continue;
        const Rgb color{Byte(sum[0] / sum[3] * 255.0f), Byte(sum[1] / sum[3] * 255.0f), Byte(sum[2] / sum[3] * 255.0f)};
        Blend(left + i, top + j, color, sum[3] / 255.0f * RoundCover(i + 0.5f, j + 0.5f, 0, 0, float(n), float(n), radius * scale_));
      }
  }

  // A soft dark edge round everything drawn so far, for text without a box.
  void Shadow(float radius, float strength) {
    const int w = out_.width, h = out_.height, r = std::max(1, int(std::lround(radius * scale_ / 2.0f)));
    std::vector<float> a(out_.pixels.size()), b(a.size());
    for (size_t i = 0; i < a.size(); ++i) a[i] = float(out_.pixels[i] >> 24) / 255.0f;
    for (int pass = 0; pass < 3; ++pass) {
      for (int y = 0; y < h; ++y)
        for (int x = 0; x < w; ++x) {
          float sum = 0.0f;
          for (int k = -r; k <= r; ++k) sum += x + k >= 0 && x + k < w ? a[size_t(y) * w + x + k] : 0.0f;
          b[size_t(y) * w + x] = sum / float(2 * r + 1);
        }
      for (int y = 0; y < h; ++y)
        for (int x = 0; x < w; ++x) {
          float sum = 0.0f;
          for (int k = -r; k <= r; ++k) sum += y + k >= 0 && y + k < h ? b[size_t(y + k) * w + x] : 0.0f;
          a[size_t(y) * w + x] = sum / float(2 * r + 1);
        }
    }
    for (size_t i = 0; i < a.size(); ++i) {
      const uint32_t p = out_.pixels[i];
      const float over = float(p >> 24) / 255.0f, under = std::min(1.0f, a[i] * 2.2f) * strength;
      out_.pixels[i] = (p & 0xFFFFFF) | uint32_t(Byte((over + under * (1.0f - over)) * 255.0f)) << 24;
    }
  }

 private:
  struct Glyph {
    int x = 0, y = 0, width = 0, height = 0;
    float advance = 0.0f;
    std::vector<uint8_t> cover;
  };

  static uint8_t Byte(float v) { return uint8_t(std::clamp(v + 0.5f, 0.0f, 255.0f)); }

  // How much of the pixel at (x, y) a box with round corners covers.
  static float RoundCover(float x, float y, float x0, float y0, float x1, float y1, float r) {
    const float qx = std::max(std::max(x0 + r - x, x - (x1 - r)), 0.0f), qy = std::max(std::max(y0 + r - y, y - (y1 - r)), 0.0f);
    return std::clamp(r + 0.5f - std::hypot(qx, qy), 0.0f, 1.0f);
  }

  void Blend(int x, int y, Rgb color, float opacity) {
    if (x < 0 || y < 0 || x >= out_.width || y >= out_.height) return;
    uint32_t& p = out_.pixels[size_t(y) * out_.width + x];
    const uint32_t o = uint32_t(opacity * 255.0f + 0.5f), keep = 255 - o;
    const uint32_t values[4] = {color.r, color.g, color.b, 255};
    uint32_t sum = 0;
    for (int k = 0; k < 4; ++k) sum |= ((p >> (8 * k) & 255) * keep + values[k] * o + 127) / 255 << (8 * k);
    p = sum;
  }

  static void Sample(const uint32_t* rgba, int width, int height, float u, float v, float* sum) {
    const float fu = std::floor(u), fv = std::floor(v);
    for (int j = 0; j < 2; ++j)
      for (int i = 0; i < 2; ++i) {
        const uint32_t p = rgba[size_t(std::clamp(int(fv) + j, 0, height - 1)) * width + std::clamp(int(fu) + i, 0, width - 1)];
        const float weight = (i ? u - fu : 1.0f - (u - fu)) * (j ? v - fv : 1.0f - (v - fv)), alpha = float(p >> 24);
        for (int k = 0; k < 3; ++k) sum[k] += float(p >> (8 * k) & 255) * alpha / 255.0f * weight;
        sum[3] += alpha * weight;
      }
  }

  template <typename F>
  void ForGlyphs(const std::string& text, Weight weight, float size, F&& each) {
    for (size_t i = 0; i < text.size();) {
      const uint8_t c = uint8_t(text[i]);
      const int extra = c >= 0xF0 ? 3 : c >= 0xE0 ? 2 : c >= 0xC0 ? 1 : 0;
      int code = extra == 3 ? c & 7 : extra == 2 ? c & 15 : extra == 1 ? c & 31 : c;
      for (int k = 1; k <= extra && i + k < text.size(); ++k) code = code << 6 | (uint8_t(text[i + k]) & 63);
      i += size_t(extra) + 1;
      each(GetGlyph(code, weight, size));
    }
  }

  const Glyph& GetGlyph(int code, Weight weight, float size) {
    const int pixels = int(std::lround(size * scale_ * 16.0f));  // the size in sixteenths of a pixel
    const auto key = std::make_tuple(code, int(weight), pixels);
    if (const auto it = glyphs_.find(key); it != glyphs_.end()) return it->second;
    if (glyphs_.size() > 2000) glyphs_.clear();  // the window was resized over and over
    if (!fonts_ready_) {
      stbtt_InitFont(&fonts_[0], kRegular, 0);
      stbtt_InitFont(&fonts_[1], kSemiBold, 0);
      fonts_ready_ = true;
    }
    const stbtt_fontinfo& font = fonts_[weight];
    const float scale = stbtt_ScaleForMappingEmToPixels(&font, pixels / 16.0f);
    Glyph g;
    int advance = 0, bearing = 0, x1 = 0, y1 = 0;
    stbtt_GetCodepointHMetrics(&font, code, &advance, &bearing);
    g.advance = float(advance) * scale;
    stbtt_GetCodepointBitmapBox(&font, code, scale, scale, &g.x, &g.y, &x1, &y1);
    g.width = std::max(0, x1 - g.x), g.height = std::max(0, y1 - g.y);
    g.cover.resize(size_t(g.width) * g.height);
    if (!g.cover.empty()) stbtt_MakeCodepointBitmap(&font, g.cover.data(), g.width, g.height, g.width, scale, scale, code);
    return glyphs_.emplace(key, std::move(g)).first->second;
  }

  float scale_ = 1.0f;
  Picture out_;
  std::map<std::tuple<int, int, int>, Glyph> glyphs_;
  stbtt_fontinfo fonts_[2] = {};
  bool fonts_ready_ = false;
};

// ---- The FPS overlay

struct Row {
  std::string name, value, more;  // grey, white, grey
};
struct Stats {
  float fps = 0.0f;
  std::string frame_time;        // "16.7 ms"
  std::vector<float> frame_ms;   // for the line, oldest first
  std::vector<Row> rows;
  std::string clock;
};

inline Rgb FpsColor(float fps) { return fps >= 55.0f ? kGood : fps >= 28.0f ? kFair : kPoor; }
inline Rgb FrameColor(float ms) { return ms <= 18.2f ? kGood : ms <= 35.7f ? kFair : kPoor; }

// Just the number, no box.
inline Picture DrawFps(Painter& p, float scale, float fps) {
  char text[16];
  std::snprintf(text, sizeof(text), "%.0f", fps);
  p.Begin(scale, 150, 50);
  const float w = p.Text(12, 34, text, kSemiBoldWeight, 28, FpsColor(fps));
  p.Text(12 + w + 6, 34, "FPS", kSemiBoldWeight, 16, kWhite);
  p.Shadow(5, 0.8f);
  return p.Finish();
}

inline Picture DrawStats(Painter& p, float scale, const Stats& s, float opacity) {
  constexpr float kWidth = 350, kPad = 18, kRight = kWidth - kPad, kRow = 24;
  const float rows_end = 116 + float(s.rows.size() - 1) * kRow;
  p.Begin(scale, kWidth, rows_end + (s.clock.empty() ? 16 : 34));
  p.Box(kPanel, opacity, 12);
  char text[16];
  std::snprintf(text, sizeof(text), "%.0f", s.fps);
  const float w = p.Text(kPad, 42, text, kSemiBoldWeight, 34, FpsColor(s.fps));
  p.Text(kPad + w + 7, 42, "FPS", kRegularWeight, 16, kGrey);
  p.Text(kRight, 42, s.frame_time, kSemiBoldWeight, 17, kWhite, true);
  if (s.frame_ms.size() > 1) {
    // 0 at the bottom; the top is 25, 50 or 100 ms, whichever the slowest frame needs.
    const float worst = *std::max_element(s.frame_ms.begin(), s.frame_ms.end());
    const float top = worst <= 25.0f ? 25.0f : worst <= 50.0f ? 50.0f : 100.0f;
    std::vector<std::pair<float, float>> points;
    std::vector<Rgb> colors;
    for (size_t i = 0; i < s.frame_ms.size(); ++i) {
      points.emplace_back(kPad + (kWidth - 2 * kPad) * float(i) / float(s.frame_ms.size() - 1),
                          88 - 30 * std::min(s.frame_ms[i], top) / top);
      colors.push_back(FrameColor(i + 1 < s.frame_ms.size() ? std::max(s.frame_ms[i], s.frame_ms[i + 1]) : s.frame_ms[i]));
    }
    p.Line(points, colors, 1.8f);
  }
  float y = 116;
  for (const Row& row : s.rows) {
    p.Text(kPad, y, row.name, kRegularWeight, 16, kGrey);
    const float more = row.more.empty() ? 0.0f : p.Text(kRight, y, row.more, kRegularWeight, 16, kGrey, true) + 5;
    p.Text(kRight - more, y, row.value, kSemiBoldWeight, 15.5f, kWhite, true);
    y += kRow;
  }
  if (!s.clock.empty()) p.Text(kRight, rows_end + 23, s.clock, kRegularWeight, 12, kGrey, true);
  return p.Finish();
}

// ---- The achievement pop-up

inline Picture DrawPopup(Painter& p, float scale, const std::string& title, const std::string& name,
                         const std::string& score, const uint32_t* icon, int icon_width, int icon_height) {
  constexpr float kHeight = 96, kPad = 16, kIcon = 64, kMax = 760;
  const float text_x = icon ? kPad + kIcon + 18 : 24;
  p.Begin(scale, 1, 1);  // for the scale
  const float score_w = score.empty() ? 0.0f : p.Width(score, kSemiBoldWeight, 20) + 28;
  const std::string shown = p.Fit(name, kSemiBoldWeight, 23, kMax - text_x - score_w - 22);
  const float text_w = std::max(p.Width(shown, kSemiBoldWeight, 23), p.Width(title, kRegularWeight, 16));
  const float width = std::max(420.0f, text_x + text_w + score_w + 22);
  p.Begin(scale, width, kHeight);
  p.Box(kPanel, 0.8f, 14);
  if (icon) p.Icon(icon, icon_width, icon_height, kPad, kPad, kIcon, 8);
  p.Text(text_x, 40, title, kRegularWeight, 16, kGrey);
  p.Text(text_x, 68, shown, kSemiBoldWeight, 23, kWhite);
  if (!score.empty()) p.Text(width - 22, 68, score, kSemiBoldWeight, 20, kScore, true);
  return p.Finish();
}

// Where the pop-up goes (--popup_position): 1 top left, 2 top, 3 top right, 4 bottom left, 5 bottom; anything else
// bottom right. below: the height of what's in the top left corner already (the FPS overlay), 0 for nothing.
inline void PlacePopup(int position, float scale, int out_width, int out_height, int width, int height, int below, int& x,
                       int& y) {
  const int margin = int(std::lround(56.0f * scale));
  const bool top = position >= 1 && position <= 3, left = position == 1 || position == 4, middle = position == 2 || position == 5;
  x = left ? margin : middle ? (out_width - width) / 2 : out_width - width - margin;
  y = top ? margin : out_height - height - margin;
  if (position == 1 && below > 0) y = std::max(y, below + int(std::lround(16.0f * scale)));
}

}  // namespace tbc::overlay
