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
                    Text("Build one Nagori package without extracting or duplicating the 13 GB game archive.")
                        .font(.title2.bold())
                    Text("First build: select the original game ZIP and the inner engine package. Repair: select the already-built ZIP by itself. The builder appends the engine files and a new ZIP64 directory to the selected archive. Existing game payloads and paths stay in place: no extraction, decompression, recompression, or second 13 GB copy. The selected ZIP itself is modified in place.")
                        .foregroundStyle(.secondary)

                    Text("Important: the selected ZIP becomes the final port package. This app does not keep a separate 13 GB original copy. Make a backup first only if you need an untouched original archive.")
                        .font(.footnote.weight(.semibold))
                        .foregroundStyle(.orange)

                    fileCard(
                        title: "1. Original Sims 2 ZIP",
                        subtitle: "Choose the complete Legacy Collection ZIP. Its existing game files remain in their original paths.",
                        file: sourceURL,
                        action: { choosingSource = true }
                    )

                    fileCard(
                        title: "2. Nagori engine package",
                        subtitle: "Required only for the first build. Choose the inner .port.zip from the GitHub artifact, not the outer artifact-download ZIP. Leave empty for repair.",
                        file: engineURL,
                        action: { choosingEngine = true }
                    )

                    Button {
                        build()
                    } label: {
                        HStack {
                            if isBuilding { ProgressView().tint(.white) }
                            Text(isBuilding ? "Rebuilding…" : "Build / Repair ZIP")
                                .fontWeight(.bold)
                        }
                        .frame(maxWidth: .infinity)
                        .padding(.vertical, 15)
                    }
                    .buttonStyle(.borderedProminent)
                    .disabled(isBuilding || sourceURL == nil)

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
                        Label("Append-only; no second game copy", systemImage: "externaldrive")
                        Label("ZIP64-aware; preserves the original folder root", systemImage: "archivebox")
                        Label("Selected ZIP is modified in place", systemImage: "square.and.pencil")
                        Label("Preserves original game paths and STORE / DEFLATE payloads", systemImage: "lock.shield")
                    }
                    .font(.footnote)
                    .foregroundStyle(.secondary)

                    if finished {
                        Text("The ZIP structure and manifest passed local verification. Next, import this single-file package through Nagori's PC-port flow. Import and game launch still require an on-device test.")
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
        guard let sourceURL else { return }
        let selectedEngineURL = engineURL
        isBuilding = true
        finished = false
        status = selectedEngineURL == nil ? "Checking the existing package…" : "Checking both ZIP archives…"

        DispatchQueue.global(qos: .userInitiated).async {
            let sourceAccess = sourceURL.startAccessingSecurityScopedResource()
            let engineAccess = selectedEngineURL?.startAccessingSecurityScopedResource() ?? false
            defer {
                if sourceAccess { sourceURL.stopAccessingSecurityScopedResource() }
                if engineAccess, let selectedEngineURL { selectedEngineURL.stopAccessingSecurityScopedResource() }
            }

            do {
                guard let htmlURL = Bundle.main.url(forResource: "NagoriIndex", withExtension: "html") else {
                    throw PortBuildError.io("updated Nagori loader is missing from the app bundle")
                }
                let html = try Data(contentsOf: htmlURL)
                let coordinator = NSFileCoordinator(filePresenter: nil)
                var coordinationError: NSError?
                var result: Result<String, Error>?

                if let selectedEngineURL {
                    coordinator.coordinate(
                        readingItemAt: selectedEngineURL,
                        options: [],
                        writingItemAt: sourceURL,
                        options: .forReplacing,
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
                } else {
                    coordinator.coordinate(
                        writingItemAt: sourceURL,
                        options: .forReplacing,
                        error: &coordinationError
                    ) { coordinatedSource in
                        do {
                            let root = try ZipOverlayBuilder.build(
                                sourceURL: coordinatedSource,
                                engineURL: nil,
                                updatedIndexHTML: html
                            ) { message in
                                DispatchQueue.main.async { self.status = message }
                            }
                            result = .success(root)
                        } catch {
                            result = .failure(error)
                        }
                    }
                }

                if let coordinationError { throw coordinationError }
                guard let result else { throw PortBuildError.io("file coordination did not run") }
                switch result {
                case .success(let root):
                    DispatchQueue.main.async {
                        self.status = "ZIP VERIFIED\nNagori data root: \(root)\nGame payloads and paths were preserved. The selected ZIP was modified in place; keep a separate backup if you need the untouched original."
                        self.finished = true
                        self.isBuilding = false
                    }
                case .failure(let error):
                    throw error
                }
            } catch {
                DispatchQueue.main.async {
                    self.status = "BUILD STOPPED\n\(error.localizedDescription)\n\nThe builder attempts to roll back appended bytes on failure. Keep the selected file in place until the build has finished."
                    self.isBuilding = false
                }
            }
        }
    }
}
