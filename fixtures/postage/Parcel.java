final class Parcel {
    static int billableUnits(int grams) {
        if (grams <= 0) throw new IllegalArgumentException("positive weight required");
        return grams / 500;
    }
}
