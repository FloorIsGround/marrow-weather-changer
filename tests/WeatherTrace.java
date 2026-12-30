import java.util.Locale;
import jdk.jfr.consumer.RecordedEvent;
import jdk.jfr.consumer.RecordingStream;

/**
 * Test-only Java Flight Recorder listener. No transformer, game classes,
 * packet contents, address logging, or changes to packet handling.
 * Only the three protocol categories below produce one-line markers.
 */
public final class WeatherTrace {
    private static void observe(RecordedEvent event, String direction) {
        if (!event.hasField("packetId")) return;
        Object id = event.getValue("packetId");
        if (!(id instanceof String name)) return;
        String key = name.toLowerCase(Locale.ROOT);
        if (key.endsWith(":chat_command") || key.endsWith(":chat_command_signed") ||
            key.contains("chatcommand") || key.equals("chat_command") || key.equals("chat_command_signed")) {
            System.out.println("[WeatherTrace] " + direction + " command");
        } else if (key.contains("command_suggestion")) {
            System.out.println("[WeatherTrace] " + direction + " suggestion");
        } else if (key.endsWith(":chat") || key.equals("chat")) {
            System.out.println("[WeatherTrace] " + direction + " chat");
        }
    }

    public static void premain(String args) {
        RecordingStream stream = new RecordingStream();
        stream.enable("minecraft.PacketSent").withoutStackTrace();
        stream.enable("minecraft.PacketReceived").withoutStackTrace();
        stream.onEvent("minecraft.PacketSent", e -> observe(e, "sent"));
        stream.onEvent("minecraft.PacketReceived", e -> observe(e, "received"));
        Thread eventLoop = new Thread(stream::start, "Weather test event counter");
        eventLoop.setDaemon(true);
        eventLoop.start();
        System.out.println("[WeatherTrace] ready");
    }
}
