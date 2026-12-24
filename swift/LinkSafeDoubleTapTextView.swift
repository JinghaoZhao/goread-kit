import SwiftUI
import UIKit

/// Minimal standalone reference implementation accompanying:
/// "Designing an Original-First Bilingual Reader on iOS: Per-Article Mode State,
///  Link-Safe Double-Tap, and Honest Feed/TTS Boundaries"
/// https://dev.to/jinghaozhao/designing-an-original-first-bilingual-reader-on-ios-per-article-mode-state-link-safe-double-tap-2l48
///
/// Demonstrates how a non-scrolling `UITextView` inside SwiftUI can:
/// 1. Preserve native iOS text selection and link tapping (`isSelectable = true`), and
/// 2. Trigger an inline paragraph translation toggle ONLY when the user double-taps
///    actual non-link prose glyphs (ignoring taps on hyperlinks or empty trailing space).
public struct LinkSafeDoubleTapParagraphView: UIViewRepresentable {
    public let attributedText: NSAttributedString
    public let onDoubleTapProse: () -> Void

    public init(
        attributedText: NSAttributedString,
        onDoubleTapProse: @escaping () -> Void
    ) {
        self.attributedText = attributedText
        self.onDoubleTapProse = onDoubleTapProse
    }

    public func makeCoordinator() -> Coordinator {
        Coordinator(onDoubleTapProse: onDoubleTapProse)
    }

    public func makeUIView(context: Context) -> UITextView {
        let textView = UITextView()
        textView.isEditable = false
        textView.isSelectable = true
        textView.isScrollEnabled = false
        textView.backgroundColor = .clear
        textView.textContainerInset = .zero
        textView.textContainer.lineFragmentPadding = 0
        textView.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)

        let doubleTap = UITapGestureRecognizer(
            target: context.coordinator,
            action: #selector(Coordinator.handleDoubleTap(_:))
        )
        doubleTap.numberOfTapsRequired = 2
        doubleTap.delegate = context.coordinator
        textView.addGestureRecognizer(doubleTap)

        return textView
    }

    public func updateUIView(_ uiView: UITextView, context: Context) {
        context.coordinator.onDoubleTapProse = onDoubleTapProse
        if !uiView.attributedText.isEqual(to: attributedText) {
            uiView.attributedText = attributedText
            uiView.invalidateIntrinsicContentSize()
        }
    }

    public final class Coordinator: NSObject, UIGestureRecognizerDelegate {
        var onDoubleTapProse: () -> Void

        init(onDoubleTapProse: @escaping () -> Void) {
            self.onDoubleTapProse = onDoubleTapProse
        }

        @objc func handleDoubleTap(_ recognizer: UITapGestureRecognizer) {
            guard recognizer.state == .ended,
                  let textView = recognizer.view as? UITextView else { return }
            let point = recognizer.location(in: textView)
            guard Self.hitsNonLinkGlyph(in: textView, at: point) else { return }
            onDoubleTapProse()
        }

        public func gestureRecognizer(
            _ gestureRecognizer: UIGestureRecognizer,
            shouldReceive touch: UITouch
        ) -> Bool {
            guard let textView = gestureRecognizer.view as? UITextView else { return false }
            let point = touch.location(in: textView)
            return Self.hitsNonLinkGlyph(in: textView, at: point)
        }

        /// Returns `true` only when `point` lands on a laid-out character glyph
        /// that does NOT carry a `.link` attribute.
        static func hitsNonLinkGlyph(in textView: UITextView, at point: CGPoint) -> Bool {
            let layoutManager = textView.layoutManager
            let container = textView.textContainer
            let storage = textView.textStorage
            guard storage.length > 0 else { return false }

            let containerPoint = CGPoint(
                x: point.x - textView.textContainerInset.left,
                y: point.y - textView.textContainerInset.top
            )

            var fraction: CGFloat = 0
            let glyphIndex = layoutManager.glyphIndex(
                for: containerPoint,
                in: container,
                fractionOfDistanceThroughGlyph: &fraction
            )
            guard glyphIndex < layoutManager.numberOfGlyphs else { return false }

            let glyphRect = layoutManager.boundingRect(
                forGlyphRange: NSRange(location: glyphIndex, length: 1),
                in: container
            ).insetBy(dx: -6, dy: -6)
            guard glyphRect.contains(containerPoint) else { return false }

            let charIndex = layoutManager.characterIndexForGlyph(at: glyphIndex)
            guard charIndex < storage.length else { return false }

            if storage.attribute(.link, at: charIndex, effectiveRange: nil) != nil {
                return false
            }
            return true
        }
    }
}
