import Foundation
import Vision
let input=URL(fileURLWithPath:CommandLine.arguments[1]);let paths=try JSONSerialization.jsonObject(with:Data(contentsOf:input)) as! [String]
var output:[String:[[Double]]]=[:]
for path in paths {
 autoreleasepool {
  let request=VNRecognizeTextRequest();request.recognitionLevel = .accurate;request.recognitionLanguages=["zh-Hans","en-US"];request.usesLanguageCorrection=false
  do { try VNImageRequestHandler(url:URL(fileURLWithPath:path)).perform([request]);output[path]=(request.results ?? []).map { r in let b=r.boundingBox;return [Double(b.minX),Double(1-b.maxY),Double(b.width),Double(b.height)]} } catch { output[path]=[] }
 }
}
try JSONSerialization.data(withJSONObject:output).write(to:URL(fileURLWithPath:CommandLine.arguments[2]))
