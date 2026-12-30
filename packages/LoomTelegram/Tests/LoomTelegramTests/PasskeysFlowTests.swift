import LoomCore
import LoomTelegram
import XCTest

final class PasskeysFlowTests: XCTestCase {
    private final class Calls {
        var limitUpdate: ((Value) -> Void)?
        var limit: Int? { didSet { limitUpdate?(limit.map(Value.int) ?? .null) } }
        var limitKeys: [String] = []
        var creations: [Int: (Value) -> Void] = [:]
        var deletions: [(id: String, call: LoomCall)] = []
        var cancelledCreations: [Int] = []
        var cancelledDeletions = 0
        var menus: [[Value]] = []
        var confirmations: [[Value]] = []
        var alerts: [String] = []
        var results: [Value] = []
    }

    private func passkey(_ id: String, name: String = "MacBook Pro", emojiId: Int? = nil) -> Value {
        .record(["id": .string(id), "name": .string(name), "date": .string("Oct 27, 2024 at 3:00 PM"), "emojiId": emojiId.map(Value.int) ?? .null])
    }

    private func screen(_ calls: Calls, items: [Value] = []) throws -> LoomRustSession {
        let file = featureLoomFile("SettingsUI/Sources/SettingsUI/Loom/settings.privacy.passkeys.loom")
        let libraries = LoomTelegramLibraries.registry()
        libraries.implementSource("passkeys.initial") { _, _, update in
            update(.list(items))
            return {}
        }
        libraries.implementSource("account.config") { args, _, update in
            calls.limitKeys.append(args[0].text)
            calls.limitUpdate = update
            update(calls.limit.map(Value.int) ?? .null)
            return {}
        }
        libraries.implementSource("passkeys.create") { args, _, update in
            guard let attempt = args.first?.asInt, attempt > 0 else { return {} }
            calls.creations[attempt] = update
            return { calls.cancelledCreations.append(attempt) }
        }
        libraries.implementAsync("passkeys.delete") { args, call in
            calls.deletions.append((args[0].text, call))
            call.onCancel { calls.cancelledDeletions += 1 }
        }
        libraries.implementAction("ui.menu") { args, _ in calls.menus.append(args) }
        libraries.implementAction("ui.confirm") { args, _ in calls.confirmations.append(args) }
        libraries.implementAction("ui.info") { args, _ in calls.alerts.append(args[0].text) }
        libraries.implementAction("ui.done") { args, _ in calls.results.append(args.first ?? .null) }
        let document = try Document(data: compileFeatureLoom(file, libraries: libraries).encoded())
        XCTAssertEqual(document.meta["button"], .string("Passkeys.CreatePasskey"))
        XCTAssertEqual(document.meta["buttonEnabled"], .string("createEnabled"))
        XCTAssertEqual(document.meta["returnKey"], .string("primary"))
        let runtime = LoomRustSession(document: document, libraries: libraries, trust: .app)
        runtime.activateSources()
        _ = runtime.flush()
        return runtime
    }

    private func elements(_ runtime: LoomRustSession, matching match: (Element) -> Bool) -> [Element] {
        _ = runtime.flush()
        runtime.realizeFixtureRows()
        var found: [Element] = match(runtime.root) ? [runtime.root] : []
        runtime.root.forEachDescendant { if match($0) { found.append($0) } }
        return found
    }

    private func openDeleteMenu(_ runtime: LoomRustSession, id: String) throws {
        let row = try XCTUnwrap(elements(runtime) { $0.style.id == id }.first)
        XCTAssertNil(row.style.onTap)
        runtime.perform(action: try XCTUnwrap(row.style.onMenu), on: row)
    }

    private func handle(_ event: String, in runtime: LoomRustSession) {
        XCTAssertTrue(runtime.handle(event), event)
        _ = runtime.flush()
    }

    private func settle(_ runtime: LoomRustSession, _ deliver: () -> Void) {
        let delivered = XCTestExpectation(description: "Callback settled")
        deliver()
        DispatchQueue.main.async { delivered.fulfill() }
        XCTAssertEqual(XCTWaiter.wait(for: [delivered], timeout: 1), .completed)
        _ = runtime.flush()
    }

    private func pendingRow(_ runtime: LoomRustSession, id: String) throws -> Bool {
        let row = try XCTUnwrap(elements(runtime) { $0.style.id == id }.first)
        var spinner = row.kind == .infiniteProgress
        row.forEachDescendant { if $0.kind == .infiniteProgress { spinner = true } }
        XCTAssertEqual(row.style.busy, spinner)
        return spinner
    }

    private func creation(_ attempt: Int, _ status: String, passkey: Value = .null) -> Value {
        .record(["attempt": .int(attempt), "status": .string(status), "passkey": passkey])
    }

    func testCreationSwitchesFromEmptyToPopulatedAndReplacesAnExistingID() throws {
        let calls = Calls()
        let runtime = try screen(calls)
        XCTAssertEqual(elements(runtime) { $0.kind == .media }.first?.style.height, 100)
        XCTAssertTrue(elements(runtime) { $0.style.background == .token("card") }.isEmpty)
        handle("primary", in: runtime)
        handle("primary", in: runtime)
        XCTAssertEqual(calls.creations.keys.sorted(), [1])
        XCTAssertEqual(runtime.value(of: "createEnabled"), .bool(false))

        let original = passkey("mac", emojiId: 123)
        calls.creations[1]?(creation(1, "created", passkey: original))
        let media = elements(runtime) { $0.kind == .media }
        XCTAssertEqual(media.map { $0.style.image }, ["lottie:keychain", "emoji:123"])
        XCTAssertEqual(media.map { $0.style.height }, [80, 30])
        XCTAssertEqual(elements(runtime) { $0.style.background == .token("card") }.count, 1)
        XCTAssertEqual(runtime.value(of: "items"), .list([original]))
        XCTAssertEqual(runtime.value(of: "createEnabled"), .bool(true))

        handle("primary", in: runtime)
        let updated = passkey("mac", name: "MacBook Air")
        calls.creations[2]?(creation(2, "created", passkey: updated))
        XCTAssertEqual(runtime.value(of: "items"), .list([updated]))
        XCTAssertTrue(calls.alerts.isEmpty)
    }

    func testLimitUsesCurrentConfigurationAndCountsExistingPasskeys() throws {
        let calls = Calls()
        let runtime = try screen(calls, items: [passkey("mac"), passkey("phone")])
        calls.limit = 1
        handle("primary", in: runtime)
        XCTAssertEqual(calls.limitKeys, ["passkeys_account_passkeys_max"])
        XCTAssertEqual(calls.alerts, ["Passkeys.MaxLimitReached"])
        XCTAssertTrue(calls.creations.isEmpty)
        XCTAssertEqual(runtime.value(of: "createEnabled"), .bool(true))

        calls.limit = 3
        handle("primary", in: runtime)
        XCTAssertEqual(calls.creations.keys.sorted(), [1])
    }

    func testCancellationAndRepeatedFailuresAllowAnotherAttempt() throws {
        let calls = Calls()
        let runtime = try screen(calls)
        handle("primary", in: runtime)
        calls.creations[1]?(creation(1, "cancelled"))
        XCTAssertTrue(calls.alerts.isEmpty)
        XCTAssertEqual(runtime.value(of: "createEnabled"), .bool(true))

        for attempt in 2...3 {
            handle("primary", in: runtime)
            calls.creations[attempt]?(creation(attempt, "failed"))
            XCTAssertEqual(runtime.value(of: "createEnabled"), .bool(true))
        }
        XCTAssertEqual(calls.alerts, ["UnknownError", "UnknownError"])
        XCTAssertEqual(runtime.value(of: "items"), .list([]))
    }

    func testContextMenuConfirmsDeletionAndCanRetryAfterFailureOrCancellation() throws {
        let calls = Calls()
        let runtime = try screen(calls, items: [passkey("mac")])
        try openDeleteMenu(runtime, id: "mac")
        XCTAssertEqual(calls.menus, [[.string("deletePicked"), .list([
            .record(["title": .string("Passkeys.Delete"), "id": .string("mac"), "destructive": .bool(true), "icon": .string("menu_delete")]),
        ])]])
        XCTAssertTrue(runtime.handle("deletePicked", [.string("missing")]))
        XCTAssertTrue(calls.confirmations.isEmpty)
        XCTAssertTrue(runtime.handle("deletePicked", [.string("mac")]))
        XCTAssertEqual(calls.confirmations, [[.string("deleteConfirmed"), .string("Passkeys.DeleteTitle"), .string("Passkeys.DeleteConfirmation"), .string("Passkeys.Delete"), .bool(true), .string("Modal.Cancel")]])
        XCTAssertTrue(calls.deletions.isEmpty)

        let outcomes: [(LoomCall) -> Void] = [
            { $0.reply(.bool(false)) },
            { $0.fail(.string("network")) },
            { $0.fail(.string("cancelled")) },
            { $0.reply(.bool(true)) },
        ]
        for (index, outcome) in outcomes.enumerated() {
            XCTAssertFalse(try pendingRow(runtime, id: "mac"))
            XCTAssertTrue(runtime.handle("deletePicked", [.string("mac")]))
            handle("deleteConfirmed", in: runtime)
            XCTAssertEqual(calls.deletions.map(\.id), Array(repeating: "mac", count: index + 1))
            let deletion = try XCTUnwrap(calls.deletions.last?.call)
            XCTAssertEqual(runtime.value(of: "busy"), .string("mac"))
            XCTAssertTrue(try pendingRow(runtime, id: "mac"))
            let confirmations = calls.confirmations.count
            XCTAssertTrue(runtime.handle("deletePicked", [.string("mac")]))
            handle("deleteConfirmed", in: runtime)
            XCTAssertEqual(calls.confirmations.count, confirmations)
            XCTAssertEqual(calls.deletions.count, index + 1)
            settle(runtime) { outcome(deletion) }
            XCTAssertEqual(runtime.value(of: "busy"), .string(""))
        }
        XCTAssertEqual(calls.deletions.count, 4)
        XCTAssertEqual(calls.alerts, ["UnknownError", "UnknownError"])
        XCTAssertEqual(runtime.value(of: "items"), .list([]))
        XCTAssertEqual(elements(runtime) { $0.kind == .media }.first?.style.height, 100)
    }

    func testClosingCancelsBothSourcesAndIgnoresLateResults() throws {
        let mac = passkey("mac")
        for (first, second) in [("primary", "deleteConfirmed"), ("deleteConfirmed", "primary")] {
            let creating = first == "primary"
            let calls = Calls()
            let runtime = try screen(calls, items: [mac])
            try openDeleteMenu(runtime, id: "mac")
            XCTAssertTrue(runtime.handle("deletePicked", [.string("mac")]))
            XCTAssertEqual(calls.confirmations.count, 1)
            handle(first, in: runtime)
            handle(second, in: runtime)
            XCTAssertTrue(runtime.handle("deletePicked", [.string("mac")]))
            XCTAssertEqual(calls.confirmations.count, 1)
            XCTAssertEqual(calls.creations.keys.sorted(), creating ? [1] : [])
            XCTAssertEqual(calls.deletions.map(\.id), creating ? [] : ["mac"])
            XCTAssertTrue(calls.cancelledCreations.isEmpty)
            XCTAssertTrue(calls.results.isEmpty)

            handle("close", in: runtime)
            XCTAssertEqual(runtime.value(of: "closed"), .bool(true))
            XCTAssertEqual(calls.results, [.null])
            XCTAssertEqual(calls.cancelledCreations, creating ? [1] : [])
            XCTAssertEqual(calls.cancelledDeletions, 0)
            runtime.cancelPendingAwaits()
            XCTAssertEqual(calls.cancelledDeletions, creating ? 0 : 1)
            if creating {
                let update = try XCTUnwrap(calls.creations[1])
                settle(runtime) { update(creation(1, "created", passkey: passkey("late"))) }
            } else {
                let deletion = try XCTUnwrap(calls.deletions.first?.call)
                settle(runtime) { deletion.reply(.bool(true)) }
            }
            XCTAssertEqual(runtime.value(of: "items"), .list([mac]))
            XCTAssertTrue(calls.alerts.isEmpty)
            XCTAssertEqual(calls.results, [.null])
        }
    }
}
