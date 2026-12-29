import Foundation
import Photos

extension Studio {
    /// Adds a picture to your photos. It never sees the ones that are there.
    static func keep(_ jpeg: Data) async throws {
        let allowed = await PHPhotoLibrary.requestAuthorization(for: .addOnly)
        guard allowed == .authorized || allowed == .limited else { throw Problem.said("Spot Me Bro can't add to your photos. You can change that in the Settings app.") }
        try await PHPhotoLibrary.shared().performChanges { PHAssetCreationRequest.forAsset().addResource(with: .photo, data: jpeg, options: nil) }
    }
}
