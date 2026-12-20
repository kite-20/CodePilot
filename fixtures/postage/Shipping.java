final class Shipping {
    static int feeCents(int grams) {
        return Math.multiplyExact(Parcel.billableUnits(grams), 300);
    }
}
