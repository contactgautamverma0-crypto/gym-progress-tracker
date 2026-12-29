import CoreText
import SwiftUI

/// Midnight lime, the same colours as the website.
enum Theme {
    static let background = Color(red: 11 / 255, green: 15 / 255, blue: 20 / 255)
    static let card = Color(red: 20 / 255, green: 26 / 255, blue: 34 / 255)
    static let raised = Color(red: 31 / 255, green: 39 / 255, blue: 50 / 255)
    static let line = Color(red: 74 / 255, green: 85 / 255, blue: 102 / 255)
    static let text = Color(red: 242 / 255, green: 245 / 255, blue: 248 / 255)
    static let quiet = Color(red: 163 / 255, green: 174 / 255, blue: 189 / 255)
    static let lime = Color(red: 200 / 255, green: 245 / 255, blue: 61 / 255)
    static let limeSoft = lime.opacity(0.14)
    static let onLime = background
    static let flame = Color(red: 1, green: 122 / 255, blue: 69 / 255)
}

enum Face: String, CaseIterable {
    case regular = "SpotArchivo-Regular"
    case bold = "SpotArchivo-Bold"
    case black = "SpotArchivo-ExtraBold"

    /// Loads the fonts from this app or extension, once.
    static let ready: Bool = {
        for face in allCases {
            guard let url = Bundle.main.url(forResource: face.rawValue, withExtension: "ttf") else { continue }
            CTFontManagerRegisterFontsForURL(url as CFURL, .process, nil)
        }
        return true
    }()
}

extension Font {
    /// The website's font. It still grows with the text size set on the phone.
    static func spot(_ size: CGFloat, _ face: Face = .regular, relativeTo style: Font.TextStyle = .body) -> Font {
        _ = Face.ready
        return .custom(face.rawValue, size: size, relativeTo: style)
    }
}

extension Double {
    /// "82.5" or "80", never "80.0".
    var plain: String { formatted(.number.precision(.fractionLength(0...2)).grouping(.never)) }
}

func setText(_ weight: Double, _ reps: Int) -> String { "\(weight.plain) kg × \(reps)" }

func plural(_ count: Int, _ word: String) -> String { count == 1 ? "1 \(word)" : "\(count) \(word)s" }
