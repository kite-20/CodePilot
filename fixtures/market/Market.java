final class Market {
    static String zone(boolean chilled, boolean large) {
        return Routing.choose(chilled, large);
    }
}
