using System.Text.Json.Serialization;
using HIDMaestro;

namespace PocketGamepad.HidMaestroHost;

internal sealed class HostCommand
{
    [JsonPropertyName("type")]
    public string Type { get; set; } = string.Empty;

    [JsonPropertyName("backend")]
    public string? Backend { get; set; }

    [JsonPropertyName("profile")]
    public string? Profile { get; set; }

    [JsonPropertyName("allowUsbipFallback")]
    public bool AllowUsbipFallback { get; set; }

    [JsonPropertyName("buttons")]
    public ButtonsPayload? Buttons { get; set; }

    [JsonPropertyName("hatDegrees")]
    public float? HatDegrees { get; set; }

    [JsonPropertyName("axes")]
    public AxesPayload? Axes { get; set; }
}

internal sealed class ButtonsPayload
{
    [JsonPropertyName("a")] public bool A { get; set; }
    [JsonPropertyName("b")] public bool B { get; set; }
    [JsonPropertyName("x")] public bool X { get; set; }
    [JsonPropertyName("y")] public bool Y { get; set; }
    [JsonPropertyName("lb")] public bool Lb { get; set; }
    [JsonPropertyName("rb")] public bool Rb { get; set; }
    [JsonPropertyName("start")] public bool Start { get; set; }
    [JsonPropertyName("back")] public bool Back { get; set; }
    [JsonPropertyName("guide")] public bool Guide { get; set; }
}

internal sealed class AxesPayload
{
    [JsonPropertyName("leftStickX")] public float LeftStickX { get; set; } = 0.5f;
    [JsonPropertyName("leftStickY")] public float LeftStickY { get; set; } = 0.5f;
    [JsonPropertyName("rightStickX")] public float RightStickX { get; set; } = 0.5f;
    [JsonPropertyName("rightStickY")] public float RightStickY { get; set; } = 0.5f;
    [JsonPropertyName("leftTrigger")] public float LeftTrigger { get; set; } = 0.0f;
    [JsonPropertyName("rightTrigger")] public float RightTrigger { get; set; } = 0.0f;
}

internal static class GamepadStateMapper
{
    private static float Clamp01(float value)
    {
        if (!float.IsFinite(value)) return 0.5f;
        return Math.Clamp(value, 0.0f, 1.0f);
    }

    private static float ClampTrigger01(float value)
    {
        if (!float.IsFinite(value)) return 0.0f;
        return Math.Clamp(value, 0.0f, 1.0f);
    }

    public static HMGamepadState CreateNeutralState(HMProfile profile)
    {
        return new HMGamepadState
        {
            Buttons = HMButton.None,
            Axes = HMGamepadStateHelpers.StandardAxes(
                profile,
                leftStickX: 0.5f,
                leftStickY: 0.5f,
                rightStickX: 0.5f,
                rightStickY: 0.5f,
                leftTrigger: 0.0f,
                rightTrigger: 0.0f
            )
        };
    }

    public static HMGamepadState ToHMGamepadState(HMProfile profile, HostCommand cmd)
    {
        HMButton flags = HMButton.None;
        if (cmd.Buttons is not null)
        {
            if (cmd.Buttons.A) flags |= HMButton.A;
            if (cmd.Buttons.B) flags |= HMButton.B;
            if (cmd.Buttons.X) flags |= HMButton.X;
            if (cmd.Buttons.Y) flags |= HMButton.Y;
            if (cmd.Buttons.Lb) flags |= HMButton.LeftBumper;
            if (cmd.Buttons.Rb) flags |= HMButton.RightBumper;
            if (cmd.Buttons.Start) flags |= HMButton.Start;
            if (cmd.Buttons.Back) flags |= HMButton.Back;
            if (cmd.Buttons.Guide) flags |= HMButton.Guide;
        }

        AxesPayload axes = cmd.Axes ?? new AxesPayload();
        var state = new HMGamepadState
        {
            Buttons = flags,
            Axes = HMGamepadStateHelpers.StandardAxes(
                profile,
                leftStickX: Clamp01(axes.LeftStickX),
                leftStickY: Clamp01(axes.LeftStickY),
                rightStickX: Clamp01(axes.RightStickX),
                rightStickY: Clamp01(axes.RightStickY),
                leftTrigger: ClampTrigger01(axes.LeftTrigger),
                rightTrigger: ClampTrigger01(axes.RightTrigger)
            )
        };

        if (cmd.HatDegrees.HasValue && float.IsFinite(cmd.HatDegrees.Value))
        {
            state.HatDegrees = cmd.HatDegrees.Value;
        }

        return state;
    }
}
