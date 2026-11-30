using System.Text.Json;
using HIDMaestro;

namespace PocketGamepad.HidMaestroHost;

internal static class Program
{
    private const string RequiredBackend = "umdf2";
    private const string RequiredProfile = "xbox-360-wired";

    private static readonly object StdoutLock = new();

    private static void Log(string message)
    {
        // Diagnostic logs strictly go to stderr so stdout carries pure JSON lines.
        Console.Error.WriteLine($"[{DateTime.UtcNow:HH:mm:ss}] {message}");
    }

    private static void EmitJson(object payload)
    {
        string json = JsonSerializer.Serialize(payload);
        lock (StdoutLock)
        {
            Console.Out.WriteLine(json);
            Console.Out.Flush();
        }
    }

    private static void EmitInitFailure(string status, string reason)
    {
        EmitJson(new
        {
            type = "init_result",
            ok = false,
            status,
            backend = RequiredBackend,
            profile = RequiredProfile,
            reason
        });
    }

    public static int Main(string[] args)
    {
        // Enforce UMDF2 explicitly; never allow silent fallback to USB/IP.
        Environment.SetEnvironmentVariable("HM_BACKEND", RequiredBackend);

        HMContext? context = null;
        HMController? controller = null;
        HMProfile? activeProfile = null;
        bool initialized = false;

        void SafeCleanup(string reason)
        {
            try
            {
                if (controller is not null && activeProfile is not null)
                {
                    var neutral = GamepadStateMapper.CreateNeutralState(activeProfile);
                    controller.SubmitState(in neutral);
                }
            }
            catch (Exception ex)
            {
                Log($"Warning during neutral reset ({reason}): {ex.Message}");
            }

            try
            {
                controller?.Dispose();
            }
            catch (Exception ex)
            {
                Log($"Warning disposing controller ({reason}): {ex.Message}");
            }
            finally
            {
                controller = null;
            }

            try
            {
                context?.Dispose();
            }
            catch (Exception ex)
            {
                Log($"Warning disposing HMContext ({reason}): {ex.Message}");
            }
            finally
            {
                context = null;
            }
        }

        AppDomain.CurrentDomain.ProcessExit += (_, _) => SafeCleanup("process_exit");

        try
        {
            Log("PocketGamepad.HidMaestroHost started (awaiting init handshake).");

            string? line;
            while ((line = Console.In.ReadLine()) is not null)
            {
                if (string.IsNullOrWhiteSpace(line))
                {
                    continue;
                }

                HostCommand? cmd;
                try
                {
                    cmd = JsonSerializer.Deserialize<HostCommand>(line);
                }
                catch (JsonException jsonEx)
                {
                    Log($"Malformed JSON command: {jsonEx.Message}");
                    EmitJson(new { type = "error", reason = "Malformed JSON command." });
                    continue;
                }

                if (cmd is null)
                {
                    continue;
                }

                switch (cmd.Type)
                {
                    case "init":
                    {
                        if (!string.Equals(cmd.Backend, RequiredBackend, StringComparison.OrdinalIgnoreCase))
                        {
                            EmitInitFailure("error", $"Only '{RequiredBackend}' backend is permitted.");
                            return 1;
                        }
                        if (cmd.AllowUsbipFallback)
                        {
                            EmitInitFailure("error", "USB/IP fallback is strictly prohibited.");
                            return 1;
                        }
                        if (!string.Equals(cmd.Profile, RequiredProfile, StringComparison.OrdinalIgnoreCase))
                        {
                            EmitInitFailure("error", $"Expected profile '{RequiredProfile}'.");
                            return 1;
                        }

                        try
                        {
                            context = new HMContext(HMBackend.Umdf2);
                            if (!context.IsDriverInstalled)
                            {
                                Log("HIDMaestro UMDF2 driver is not installed in DriverStore.");
                                EmitInitFailure(
                                    "unavailable",
                                    "HIDMaestro UMDF2 driver is not installed. Approve and run Phase B driver setup first."
                                );
                                return 2;
                            }

                            context.LoadDefaultProfiles();
                            activeProfile = context.GetProfile(RequiredProfile);
                            if (activeProfile is null)
                            {
                                EmitInitFailure("error", $"Profile '{RequiredProfile}' was not found in HIDMaestro catalog.");
                                return 3;
                            }

                            controller = context.CreateController(activeProfile);
                            var neutral = GamepadStateMapper.CreateNeutralState(activeProfile);
                            controller.SubmitState(in neutral);
                            initialized = true;

                            Log("HIDMaestro UMDF2 virtual Xbox 360 controller initialized.");
                            EmitJson(new
                            {
                                type = "init_result",
                                ok = true,
                                status = "active",
                                backend = RequiredBackend,
                                profile = RequiredProfile
                            });
                        }
                        catch (Exception initEx)
                        {
                            Log($"HIDMaestro UMDF2 initialization failed: {initEx.Message}");
                            EmitInitFailure("unavailable", $"UMDF2 initialization failed: {initEx.Message}");
                            SafeCleanup("init_failed");
                            return 4;
                        }
                        break;
                    }

                    case "update":
                    {
                        if (!initialized || controller is null || activeProfile is null)
                        {
                            EmitJson(new { type = "error", reason = "Controller not initialized." });
                            continue;
                        }

                        var state = GamepadStateMapper.ToHMGamepadState(activeProfile, cmd);
                        controller.SubmitState(in state);
                        break;
                    }

                    case "reset":
                    {
                        if (initialized && controller is not null && activeProfile is not null)
                        {
                            var neutral = GamepadStateMapper.CreateNeutralState(activeProfile);
                            controller.SubmitState(in neutral);
                            Log("Controller reset to neutral.");
                        }
                        break;
                    }

                    case "shutdown":
                    {
                        Log("Shutdown command received.");
                        SafeCleanup("shutdown");
                        EmitJson(new { type = "ack", status = "closed" });
                        return 0;
                    }

                    default:
                    {
                        EmitJson(new { type = "error", reason = $"Unknown command '{cmd.Type}'." });
                        break;
                    }
                }
            }

            Log("Stdin closed (EOF); shutting down safely.");
            return 0;
        }
        catch (Exception fatalEx)
        {
            Log($"Fatal helper error: {fatalEx}");
            EmitJson(new { type = "error", reason = fatalEx.Message });
            return 1;
        }
        finally
        {
            SafeCleanup("finally");
        }
    }
}
