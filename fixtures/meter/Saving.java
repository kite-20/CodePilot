final class Saving {
    static int points(int prior, int now) {
        int amount = History.delta(prior, now);
        return Credits.convert(amount);
    }
}
