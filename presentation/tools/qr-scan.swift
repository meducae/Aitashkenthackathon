// Decodes every QR code in an image with Apple's Vision framework, an independent decoder from the generator
// (qrcode on npm). Prints one decoded payload per line. Used by qr.mjs; macOS only.
//
//   swift presentation/tools/qr-scan.swift <image>
import Foundation
import Vision

guard CommandLine.arguments.count == 2 else {
  FileHandle.standardError.write("usage: swift qr-scan.swift <image>\n".data(using: .utf8)!)
  exit(2)
}
let url = URL(fileURLWithPath: CommandLine.arguments[1])
let request = VNDetectBarcodesRequest()
request.symbologies = [.qr]
do {
  try VNImageRequestHandler(url: url, options: [:]).perform([request])
} catch {
  FileHandle.standardError.write("scan failed: \(error)\n".data(using: .utf8)!)
  exit(1)
}
for observation in request.results ?? [] {
  if let payload = observation.payloadStringValue { print(payload) }
}
