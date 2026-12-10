import Vision
import AppKit
import Foundation

// Usage: ocr <image> [--json]
// Plain mode: rows reconstructed by y-position, cells joined by " | ".
// JSON mode: [{"t": text, "x": minX, "y": midY(top=0), "w": width, "h": height}] in normalised image coords.
let args = CommandLine.arguments
let url = URL(fileURLWithPath: args[1])
let json = args.contains("--json")
guard let img = NSImage(contentsOf: url), let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) else {
  FileHandle.standardError.write("load fail\n".data(using: .utf8)!); exit(1) }
let req = VNRecognizeTextRequest()
req.recognitionLevel = .accurate
req.usesLanguageCorrection = false
req.minimumTextHeight = 0.004
try VNImageRequestHandler(cgImage: cg).perform([req])
let obs = req.results ?? []
if json {
  var out: [[String: Any]] = []
  for o in obs {
    let b = o.boundingBox
    out.append(["t": o.topCandidates(1).first?.string ?? "", "x": b.minX, "y": 1 - b.midY, "w": b.width, "h": b.height])
  }
  let data = try JSONSerialization.data(withJSONObject: out, options: [])
  print(String(data: data, encoding: .utf8)!)
} else {
  var items: [(CGFloat, CGFloat, String)] = []
  for o in obs { items.append((o.boundingBox.midY, o.boundingBox.minX, o.topCandidates(1).first?.string ?? "")) }
  items.sort { abs($0.0 - $1.0) > 0.006 ? $0.0 > $1.0 : $0.1 < $1.1 }
  var lastY: CGFloat = -1; var line = ""
  for (y, _, s) in items {
    if lastY >= 0 && abs(y - lastY) > 0.006 { print(line); line = "" }
    line += (line.isEmpty ? "" : " | ") + s; lastY = y }
  print(line)
}
