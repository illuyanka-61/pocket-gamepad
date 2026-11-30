# Project Overview

## 1. Project identity

**Name:** PocketGamepad  
**Type:** Android-to-Windows wireless game controller  
**Primary target:** Windows 11 laptop + Android phone  
**Initial connection:** Local Wi-Fi  
**Interface:** Mobile browser, landscape orientation  
**Development style:** Incremental, beginner-friendly, AI-assisted

## 2. Problem

A person may want to play a PC game with a controller but may not own a physical gamepad. PocketGamepad explores whether an Android phone can provide a convenient touchscreen controller for compatible Windows games.

## 3. Product vision

Turn an Android phone into a responsive, full-layout Xbox-style controller. The phone displays virtual controls; a Windows desktop application receives their state and exposes it to games through a compatible virtual gamepad backend.

The intended controller layout includes:
- Left and right analog sticks.
- A, B, X, and Y face buttons.
- D-pad.
- LB and RB bumpers.
- LT and RT analog triggers.
- Start and Back/Menu buttons.
- Xbox/Guide button, if the chosen backend and Windows behavior support it.

## 4. Target user and usage

The initial target user is the project developer, testing on:
- A Windows 11 laptop.
- An Android phone with a modern browser.
- Both devices connected to the same local Wi-Fi network (or a phone hotspot, if local device-to-device traffic is permitted).

This is initially a personal learning project, not a commercial product.

## 5. Product principles

1. **Understandable:** The developer should be able to explain how each component works.
2. **Incremental:** Implement and verify one milestone at a time.
3. **Useful:** The final system should work with real games that support compatible XInput controllers.
4. **Replaceable:** The Windows virtual-gamepad backend must be isolated behind an adapter.
5. **Safe:** The server should remain on the local network, authenticate the controller client, validate inputs, and release inputs on disconnect.
6. **Honest:** Do not claim low latency, broad game compatibility, or complete Xbox parity until measured and tested.

## 6. Scope

### In scope for the planned first version

- Android browser-based controller UI.
- Landscape-oriented full controller layout.
- Multi-touch controls.
- Local Wi-Fi connection.
- WebSocket input transport.
- Python Windows desktop receiver.
- Input normalization and mapping.
- A validated virtual Xbox-compatible controller backend.
- Connection status and basic latency diagnostics.
- Safe disconnect behavior.
- Basic setup instructions and tests.

### Out of scope for the first version

- Public internet access or remote play over the internet.
- iOS support.
- Native Android application.
- Bluetooth HID emulation.
- Multiple simultaneous phones/controllers.
- Cloud accounts, user registration, or cloud storage.
- Game-specific profiles for many individual games.
- Haptics/vibration feedback.
- Gyroscope/motion controls.
- Advanced customization marketplace.
- Writing a custom Windows kernel driver.

These may be considered only after the core version is reliable.

## 7. Definition of success

The project is successful when:
1. The phone opens the controller interface in Android Chrome.
2. The phone pairs with the Windows application over the local network.
3. Button, stick, and trigger changes arrive correctly at the desktop receiver.
4. The selected backend creates a virtual controller recognized by Windows.
5. A compatible game responds to the mapped controls.
6. Disconnecting the phone releases all virtual buttons and returns axes/triggers to neutral.
7. The developer can explain the architecture, protocol, and key code paths.

## 8. Known risks

- Virtual gamepad drivers can be outdated, require elevated installation, or behave differently across Windows versions.
- Some games accept XInput controllers; others may use different input systems or ignore virtual devices.
- Wi-Fi latency and packet jitter depend on the router, signal quality, and device load.
- Browser touch behavior differs across devices, so multi-touch and pointer handling must be tested on the actual Android phone.
- Mobile browsers may suspend tabs or throttle background activity. The controller should be used in the foreground with the screen kept awake where possible.
