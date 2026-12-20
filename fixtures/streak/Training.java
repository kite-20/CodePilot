final class Training {
    static int longest(boolean[] days) {
        int run = 0, best = 0;
        for (boolean done : days) {
            if (done) run++;
            else run = 1;
            best = Math.max(best, run);
        }
        return best;
    }
}
