import Foundation
import Vision
import AppKit
for path in CommandLine.arguments.dropFirst() {
    do {
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.recognitionLanguages = ["zh-Hans", "en-US"]
        request.usesLanguageCorrection = false
        let handler = VNImageRequestHandler(url: URL(fileURLWithPath:path))
        try handler.perform([request])
        let rows = (request.results ?? []).compactMap { observation -> [String:Any]? in
            guard let candidate = observation.topCandidates(1).first else { return nil }
            let b=observation.boundingBox
            return ["text":candidate.string,"confidence":candidate.confidence,
                    "box":[b.origin.x,1-b.origin.y-b.height,b.width,b.height]]
        }
        let result:[String:Any] = ["path":path,"lines":rows]
        let data=try JSONSerialization.data(withJSONObject:result,options:[.sortedKeys])
        print(String(data:data,encoding:.utf8)!)
    } catch {
        let data=try! JSONSerialization.data(withJSONObject:["path":path,"error":error.localizedDescription])
        print(String(data:data,encoding:.utf8)!)
    }
}
