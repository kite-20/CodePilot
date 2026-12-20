public final class PlaybackTest {
    public static void main(String[] args) {
        int actual = Playback.wholeMinutes(125);
        if (actual != 2) {
            throw new AssertionError("125 seconds: expected 2 minutes, got " + actual);
        }
        System.out.println("PASS original");
    }
}
