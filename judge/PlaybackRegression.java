public final class PlaybackRegression {
    public static void main(String[] args) {
        int[][] examples = {{0,0}, {1,0}, {59,0}, {60,1}, {61,1}, {119,1},
                            {120,2}, {3599,59}, {3600,60}, {Integer.MAX_VALUE,35791394}};
        for (int[] pair : examples) {
            if (Playback.wholeMinutes(pair[0]) != pair[1]) {
                throw new AssertionError("duration mismatch at " + pair[0]);
            }
        }
        System.out.println("PASS regression");
    }
}
