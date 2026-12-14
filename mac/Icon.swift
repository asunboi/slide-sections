import AppKit

let size = NSSize(width: 1024, height: 1024)
let image = NSImage(size: size)
image.lockFocus()
NSColor.clear.setFill()
NSRect(origin: .zero, size: size).fill()
let green = NSColor(calibratedRed: 0.157, green: 0.392, blue: 0.322, alpha: 1)
green.setFill()
NSBezierPath(roundedRect: NSRect(x: 52, y: 52, width: 920, height: 920), xRadius: 205, yRadius: 205).fill()
let paper = NSColor(calibratedRed: 0.97, green: 0.98, blue: 0.96, alpha: 1)
paper.setFill()
NSBezierPath(roundedRect: NSRect(x: 202, y: 343, width: 620, height: 402), xRadius: 28, yRadius: 28).fill()
green.withAlphaComponent(0.8).setFill()
NSBezierPath(roundedRect: NSRect(x: 266, y: 634, width: 343, height: 24), xRadius: 12, yRadius: 12).fill()
green.withAlphaComponent(0.23).setFill()
NSBezierPath(roundedRect: NSRect(x: 266, y: 570, width: 482, height: 16), xRadius: 8, yRadius: 8).fill()
NSBezierPath(roundedRect: NSRect(x: 266, y: 526, width: 365, height: 16), xRadius: 8, yRadius: 8).fill()
paper.setStroke()
paper.setFill()
for i in 0..<5 {
    let dot = NSBezierPath(ovalIn: NSRect(x: 294 + CGFloat(i) * 96, y: 219, width: 52, height: 52))
    dot.lineWidth = 7
    if i == 2 { dot.fill() } else { dot.stroke() }
}
image.unlockFocus()
guard let tiff = image.tiffRepresentation, let bitmap = NSBitmapImageRep(data: tiff), let data = bitmap.representation(using: .png, properties: [:]) else { fatalError("Could not render icon") }
try data.write(to: URL(fileURLWithPath: CommandLine.arguments[1]))
