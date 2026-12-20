final class Studio {
    static boolean open(int hour) {
        return hour >= 9 && hour < 12 && hour >= 14 && hour < 17;
    }
}
