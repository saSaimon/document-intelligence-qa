import AppKit
import CoreImage
import CoreText
import Foundation
import Vision

struct Document: Decodable {
    let id: String
    let template: String
    let fields: [String:String]
    let lines: [String]
    let total_line: Int
}
struct CaseSpec: Decodable {
    let id: String
    let document_id: String
    let mutation: String
    let template: String
}
struct Corpus: Decodable {
    let docs: [Document]
    let cases: [CaseSpec]
}
struct OCRLine: Codable {
    let text: String
    let confidence: Float
    let x: Double
    let y: Double
    let w: Double
    let h: Double
}
struct Result: Codable {
    let id: String
    let lines: [OCRLine]
    let width: Int
    let height: Int
    let elapsed_ms: Double
    let revision: Int
    let error: String?
}
let colorSpace = CGColorSpaceCreateDeviceRGB()
let ciContext = CIContext(options:[.cacheIntermediates:false])
let sampleFolder = URL(fileURLWithPath: CommandLine.arguments[2], isDirectory:true)
func context(_ width:Int,_ height:Int) -> CGContext {
    CGContext(data:nil,width:width,height:height,bitsPerComponent:8,bytesPerRow:width*4,space:colorSpace,bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue)!
}
func text(_ str:String, _ fontName:String,_ size:CGFloat,_ x:CGFloat,_ y:CGFloat,_ c:CGContext,_ color:CGColor) {
    let attrs:[NSAttributedString.Key:Any] = [.font:CTFontCreateWithName(fontName as CFString,size,nil), .foregroundColor:color]
    let line=CTLineCreateWithAttributedString(NSAttributedString(string:str,attributes:attrs))
    c.textPosition=CGPoint(x:x,y:y)
    CTLineDraw(line,c)
}
func render(_ doc:Document) -> (CGImage, CGRect) {
    let thermal = doc.template == "thermal_receipt"
    let service = doc.template == "service_invoice"
    let compact = doc.template == "purchase_receipt"
    let w=thermal ? 740 : 1000
    let h=thermal ? 980 : 1100
    let c=context(w,h)
    c.setFillColor(CGColor(red:1,green:1,blue:1,alpha:1));c.fill(CGRect(x:0,y:0,width:w,height:h))
    let font=thermal ? "Menlo" : service ? "Georgia" : compact ? "AvenirNext-Regular" : "Helvetica Neue"
    let black=CGColor(red:0.10,green:0.12,blue:0.14,alpha:1)
    let accent=CGColor(red:0.19,green:0.29,blue:0.38,alpha:1)
    let margin:CGFloat=thermal ? 38 : 66
    let top:CGFloat=CGFloat(h)-100
    let spacing:CGFloat=thermal ? 70 : 78
    var total = CGRect.zero
    for (i,line) in doc.lines.enumerated() {
        let y=top-CGFloat(i)*spacing
        let size:CGFloat=i==0 ? (thermal ? 39 : 52) : (thermal ? 28 : 35)
        let x = margin + (compact && i>=5 ? 18 : 0)
        if i==5 || i==8 || i==10 {
            c.setStrokeColor(accent);c.setLineWidth(2)
            c.move(to:CGPoint(x:margin,y:y+47));c.addLine(to:CGPoint(x:CGFloat(w)-margin,y:y+47));c.strokePath()
        }
        text(line,i==0 ? (thermal ? "Menlo-Bold":"HelveticaNeue-Bold"):font,size,x,y,c,i==0 ? accent:black)
        if i==doc.total_line {total=CGRect(x:0,y:max(0,y-18),width:CGFloat(w),height:65)}
    }
    return (c.makeImage()!,total)
}
func transformed(_ original:CGImage, _ total:CGRect,_ kind:String) -> CGImage {
    let w=original.width,h=original.height
    if kind=="clean" {return original}
    if kind=="crop_total" {
        // Crop CGImage using top-left raster coordinates above the total line.
        let top=CGFloat(h)-(total.maxY+5)
        return original.cropping(to:CGRect(x:0,y:0,width:w,height:Int(top))) ?? original
    }
    if kind=="jpeg" {
        let data=NSBitmapImageRep(cgImage:original).representation(using:.jpeg,properties:[.compressionFactor:0.13])!
        return NSBitmapImageRep(data:data)!.cgImage!
    }
    if kind=="blur" || kind=="low_contrast" {
        let input=CIImage(cgImage:original)
        let result:CIImage
        if kind=="blur" {
            result=input.clampedToExtent().applyingFilter("CIGaussianBlur",parameters:[kCIInputRadiusKey:2.8]).cropped(to:input.extent)
        } else {
            result=input.applyingFilter("CIColorControls",parameters:[kCIInputContrastKey:0.40,kCIInputBrightnessKey:0.12,kCIInputSaturationKey:0.0])
        }
        return ciContext.createCGImage(result,from:input.extent) ?? original
    }
    let c=context(w,h)
    let full=CGRect(x:0,y:0,width:w,height:h)
    c.setFillColor(CGColor(gray:1,alpha:1));c.fill(full)
    if kind=="rotate" {
        c.translateBy(x:CGFloat(w)/2,y:CGFloat(h)/2);c.rotate(by:3.0 * .pi/180);c.scaleBy(x:0.91,y:0.91)
        c.draw(original,in:CGRect(x:-CGFloat(w)/2,y:-CGFloat(h)/2,width:CGFloat(w),height:CGFloat(h)))
    } else if kind=="downsample" {
        let small=context(Int(Double(w)*0.45),Int(Double(h)*0.45));small.interpolationQuality = .medium
        small.draw(original,in:CGRect(x:0,y:0,width:small.width,height:small.height))
        c.interpolationQuality = .medium;c.draw(small.makeImage()!,in:full)
    } else {
        c.draw(original,in:full)
        if kind=="occlude_total" {
            c.setFillColor(CGColor(gray:0.76,alpha:1));c.fill(total)
        } else if kind=="noise" {
            var seed:UInt64=20261231
            func rnd()->UInt64 {seed = seed &* 6364136223846793005 &+ 1;return seed >> 32}
            for _ in 0..<9500 {
                let x=Int(rnd()%UInt64(w)),y=Int(rnd()%UInt64(h))
                let alpha=CGFloat(rnd()%40)/100.0+0.10
                c.setFillColor(CGColor(gray:0,alpha:alpha))
                c.fill(CGRect(x:x,y:y,width:1+(rnd()%3==0 ? 1:0),height:1))
            }
        }
    }
    return c.makeImage()!
}
func recognize(_ image:CGImage,_ id:String) -> Result {
    let start=Date()
    let request=VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.usesLanguageCorrection = false
    request.recognitionLanguages = ["en-US"]
    do {
        try VNImageRequestHandler(cgImage:image,options:[:]).perform([request])
        let rows=(request.results ?? []).compactMap { observation -> OCRLine? in
            guard let best=observation.topCandidates(1).first else {return nil}
            let b=observation.boundingBox
            return OCRLine(text:best.string,confidence:best.confidence,x:b.origin.x,y:b.origin.y,w:b.width,h:b.height)
        }.sorted { a,b in
            if abs(a.y-b.y)<0.012 {return a.x<b.x}
            return a.y>b.y
        }
        return Result(id:id,lines:rows,width:image.width,height:image.height,elapsed_ms:Date().timeIntervalSince(start)*1000,revision:request.revision,error:nil)
    } catch {
        return Result(id:id,lines:[],width:image.width,height:image.height,elapsed_ms:Date().timeIntervalSince(start)*1000,revision:request.revision,error:String(describing:error))
    }
}
let decoder=JSONDecoder()
let corpus=try decoder.decode(Corpus.self,from:Data(contentsOf:URL(fileURLWithPath:CommandLine.arguments[1])))
try FileManager.default.createDirectory(at:sampleFolder,withIntermediateDirectories:true)
let docs=Dictionary(uniqueKeysWithValues:corpus.docs.map{($0.id,$0)})
let encoder=JSONEncoder();encoder.outputFormatting=[.sortedKeys]
var cache:[String:(CGImage,CGRect)] = [:]
for c in corpus.cases { autoreleasepool {
    let doc=docs[c.document_id]!
    let pair=cache[doc.id] ?? render(doc)
    cache[doc.id]=pair
    let image=transformed(pair.0,pair.1,c.mutation)
    // Include clean/occlusion/crop examples and one full acquisition family, synthetic docs only.
    if (doc.id=="D101") || (doc.id.hasSuffix("01") && c.mutation=="clean") {
        let png=NSBitmapImageRep(cgImage:image).representation(using:.png,properties:[:])!
        try! png.write(to:sampleFolder.appendingPathComponent(c.id+"-"+doc.template+"-"+c.mutation+".png"))
    }
    let result=recognize(image,c.id)
    let encoded=try! encoder.encode(result)
    print(String(data:encoded,encoding:.utf8)!)
} }
