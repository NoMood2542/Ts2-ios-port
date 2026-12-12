import SwiftUI
import UniformTypeIdentifiers

@main
struct Sims2NagoriBuilderApp: App {
    var body: some Scene {
        WindowGroup {
            ContentView()
        }
    }
}

struct ContentView: View {
    @State private var sourceURL: URL?
    @State private var engineURL: URL?
    @State private var choosingSource = false
    @State private var choosingEngine = false
    @State private var isBuilding = false
    @State private var status = "Select your existing Sims 2 ZIP and the engine package. The builder checks everything before it writes."
    @State private var finished = false

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 18) {
                    Text("Build the Nagori package without making another 13 GB copy.")
                        .font(.title2.bold())
                    Text("This helper appends the engine and corrected port manifest to your existing game ZIP in place. It only works when every game entry is already ZIP STORE (method 0). If the archive is compressed, it stops without changing it.")
                        .foregroundStyle(.secondary)

                    fileCard(
                        title: "1. Original Sims 2 ZIP",
                        subtitle: "Choose the full Legacy Collection archive already on your iPhone.",
                        file: sourceURL,
                        action: { choosingSource = true }
                    )

                    fileCard(
                        title: "2. Nagori engine package",
                        subtitle: "Choose the inner Sims2-Legacy-Nagori.port.zip from the GitHub Actions download, not the outer artifact ZIP.",
                        file: engineURL,
                        action: { choosingEngine = true }
                    )

                    Button {
                        build()
                    } label: {
                        HStack {
                            if isBuilding { ProgressView().tint(.white) }
                            Text(isBuilding ? "Building…" : "Build in place")
                                .fontWeight(.bold)
                        }
                        .frame(maxWidth: .infinity)
                        .padding(.vertical, 15)
                    }
                    .buttonStyle(.borderedProminent)
                    .disabled(isBuilding || sourceURL == nil || engineURL == nil)

                    VStack(alignment: .leading, spacing: 8) {
                        Text("Status").font(.headline)
                        Text(status)
                            .font(.system(.footnote, design: .monospaced))
                            .textSelection(.enabled)
                            .frame(maxWidth: .infinity, alignment: .leading)
                    }
                    .padding()
                    .background(.thinMaterial, in: RoundedRectangle(cornerRadius: 14))

                    VStack(alignment: .leading, spacing: 6) {
                        Label("No full-game copy", systemImage: "externaldrive")
                        Label("ZIP64-aware; appends files only", systemImage: "archivebox")
                        Label("Rollback on interrupted writes", systemImage: "arrow.uturn.backward")
                        Label("Deflated source archives are rejected safely", systemImage: "lock.shield")
                    }
                    .font(.footnote)
                    .foregroundStyle(.secondary)

                    if finished {
                        Text("Next: open Files, rename the modified game ZIP to Sims2-Legacy-Nagori.port.zip, then import that single file into Nagori. Do not select a ZIP from inside the running game.")
                            .font(.callout.weight(.semibold))
                            .padding()
                            .background(Color.green.opacity(0.12), in: RoundedRectangle(cornerRadius: 12))
                    }
                }
                .padding(18)
            }
            .navigationTitle("Sims 2 Port Builder")
            .navigationBarTitleDisplayMode(.inline)
            .fileImporter(isPresented: $choosingSource, allowedContentTypes: [.zip], allowsMultipleSelection: false) { result in
                switch result {
                case .success(let urls): sourceURL = urls.first; finished = false
                case .failure(let error): status = "Could not select game ZIP: \(error.localizedDescription)"
                }
            }
            .fileImporter(isPresented: $choosingEngine, allowedContentTypes: [.zip], allowsMultipleSelection: false) { result in
                switch result {
                case .success(let urls): engineURL = urls.first; finished = false
                case .failure(let error): status = "Could not select engine package: \(error.localizedDescription)"
                }
            }
        }
        .preferredColorScheme(.dark)
    }

    @ViewBuilder
    private func fileCard(title: String, subtitle: String, file: URL?, action: @escaping () -> Void) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(title).font(.headline)
            Text(subtitle).font(.caption).foregroundStyle(.secondary)
            if let file {
                Text(file.lastPathComponent)
                    .font(.footnote.weight(.semibold))
                    .lineLimit(2)
                Button("Change file", action: action).buttonStyle(.bordered)
            } else {
                Button("Choose ZIP", action: action).buttonStyle(.bordered)
            }
        }
        .padding()
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Color.white.opacity(0.06), in: RoundedRectangle(cornerRadius: 14))
    }

    private func build() {
        guard let sourceURL, let engineURL else { return }
        isBuilding = true
        finished = false
        status = "Checking both ZIP archives…"

        DispatchQueue.global(qos: .userInitiated).async {
            let sourceAccess = sourceURL.startAccessingSecurityScopedResource()
            let engineAccess = engineURL.startAccessingSecurityScopedResource()
            defer {
                if sourceAccess { sourceURL.stopAccessingSecurityScopedResource() }
                if engineAccess { engineURL.stopAccessingSecurityScopedResource() }
            }

            do {
                guard let htmlURL = Bundle.main.url(forResource: "NagoriIndex", withExtension: "html") else {
                    throw PortBuildError.io("updated Nagori loader is missing from the app bundle")
                }
                let html = try Data(contentsOf: htmlURL)
                let coordinator = NSFileCoordinator(filePresenter: nil)
                var coordinationError: NSError?
                var result: Result<String, Error>?

                coordinator.coordinate(
                    readingItemAt: engineURL,
                    options: [],
                    writingItemAt: sourceURL,
                    options: .forMerging,
                    error: &coordinationError
                ) { coordinatedEngine, coordinatedSource in
                    do {
                        let root = try ZipOverlayBuilder.build(
                            sourceURL: coordinatedSource,
                            engineURL: coordinatedEngine,
                            updatedIndexHTML: html
                        ) { message in
                            DispatchQueue.main.async { self.status = message }
                        }
                        result = .success(root)
                    } catch {
                        result = .failure(error)
                    }
                }

                if let coordinationError { throw coordinationError }
                guard let result else { throw PortBuildError.io("file coordination did not run") }
                switch result {
                case .success(let root):
                    DispatchQueue.main.async {
                        self.status = "SUCCESS\nGame folder root: \(root)\nThe original game entries were retained. The engine and corrected manifest were appended to the same file. No second game archive was created."
                        self.finished = true
                        self.isBuilding = false
                    }
                case .failure(let error):
                    throw error
                }
            } catch {
                DispatchQueue.main.async {
                    self.status = "BUILD STOPPED\n\(error.localizedDescription)\n\nIf the source ZIP was compressed, no changes were made."
                    self.isBuilding = false
                }
            }
        }
    }
}
