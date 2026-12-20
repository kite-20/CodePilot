public final class CourierRegression {
    public static void main(String[] args) {
        for (int mask = 0; mask < 8; mask++) {
            boolean charge = Courier.surcharge((mask & 4) != 0, (mask & 2) != 0, (mask & 1) != 0);
            if (charge != (mask % 2 == 1 || mask == 6)) throw new AssertionError("zone mask " + mask);
        }
        System.out.println("PASS regression");
    }
}
