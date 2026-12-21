import XCTest

/// Run with an iOS 17+ simulator on macOS; not a radio or battery test.
final class SignalLensUITests: XCTestCase {
  func testOfflineComparisonAndUnknownDoNotRequireLocation() throws {
    let app = XCUIApplication()
    app.launchArguments = ["-AppleLanguages", "(en)", "-AppleLocale", "en_US"]
    app.launch()
    let picker = app.buttons["atlas.receiver"]
    let power = app.staticTexts["atlas.power"]
    XCTAssertTrue(power.waitForExistence(timeout: 6), "Bundled atlas should load on first launch.")
    XCTAssertEqual(power.label, "-56.6 dBm")
    let pin = app.buttons["atlas.pin"]
    reveal(pin, in: app, direction: .up)
    pin.tap()
    let compare = app.buttons["atlas.compareReceiver"]
    reveal(compare, in: app, direction: .up)
    compare.tap()
    app.buttons["Depot shadow"].firstMatch.tap()
    XCTAssertEqual(power.label, "-98.1 dBm")
    let delta = app.staticTexts["atlas.delta"]
    reveal(delta, in: app, direction: .up)
    XCTAssertEqual(delta.label, "-41.5 dB")
    reveal(picker, in: app, direction: .down)
    picker.tap()
    app.buttons["Unsurveyed corner"].firstMatch.tap()
    XCTAssertEqual(power.label, "Unavailable")
  }

  func testLiveMapWaitsForConsentAndManualNoteDoesNotRequireGPS() throws {
    let app = XCUIApplication()
    app.launchArguments = ["-AppleLanguages", "(en)", "-AppleLocale", "en_US"]
    app.launch()
    app.tabBars.buttons["Live map"].tap()
    XCTAssertTrue(app.buttons["Open live map"].waitForExistence(timeout: 3))
    XCTAssertFalse(app.buttons["Predict selected point"].exists)
    app.tabBars.buttons["Field note"].tap()
    XCTAssertTrue(app.switches["Attach GPS to this local entry"].exists)
    XCTAssertEqual(app.switches["Attach GPS to this local entry"].value as? String, "0")
    XCTAssertFalse(app.buttons["Save manual field note"].isEnabled)
  }

  func testFieldToolsHaveLabelsAndStayIdleUntilRequested() throws {
    let app = XCUIApplication()
    app.launchArguments = ["-AppleLanguages", "(en)", "-AppleLocale", "en_US"]
    app.launch()
    app.tabBars.buttons["Walk"].tap()
    // Looking at a walk/probe must not start one.
    XCTAssertTrue(app.buttons["Start local walk with GPS"].waitForExistence(timeout: 4))
    let probe = app.buttons["Run one cellular probe"]
    reveal(probe, in: app, direction: .up)
    XCTAssertFalse(app.buttons["Cancel probe"].exists)

    app.tabBars.buttons["Field note"].tap()
    let reading = app.textFields["note.rsrp"]
    XCTAssertTrue(reading.waitForExistence(timeout: 3))
    XCTAssertEqual(reading.label, "Serving-cell RSRP in dBm")
    reading.tap()
    reading.typeText("12")
    app.buttons["Done"].firstMatch.tap()
    XCTAssertTrue(app.staticTexts["Use a number from −160 to −20 dBm."].exists)
    XCTAssertEqual(app.switches["Attach GPS to this local entry"].value as? String, "0")
    let save = app.buttons["Save manual field note"]
    reveal(save, in: app, direction: .up)
    XCTAssertFalse(save.isEnabled)

    app.tabBars.buttons["Settings"].tap()
    let address = app.textFields["settings.address"]
    XCTAssertTrue(address.waitForExistence(timeout: 3))
    XCTAssertEqual(address.label, "Server address")
    XCTAssertTrue(app.buttons["Save backend"].exists)
  }

  private enum ScrollDirection { case up, down }
  private func reveal(_ element: XCUIElement, in app: XCUIApplication, direction: ScrollDirection) {
    for _ in 0..<6 where !element.isHittable {
      if direction == .up { app.swipeUp() } else { app.swipeDown() }
    }
    XCTAssertTrue(element.isHittable, "Expected control to be reachable by scrolling.")
  }
}
