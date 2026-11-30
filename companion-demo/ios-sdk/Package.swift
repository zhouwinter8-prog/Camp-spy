// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "XiaobanCompanion",
    platforms: [.iOS(.v15)],
    products: [.library(name: "XiaobanCompanion", targets: ["XiaobanCompanion"])],
    targets: [.target(name: "XiaobanCompanion", path: "Sources/CompanionClient")]
)
