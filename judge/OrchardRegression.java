public final class OrchardRegression {
    public static void main(String[] args) {
        for (int day = 1; day <= 30; day++) {
            boolean open = switch (day) { case 4, 5, 6, 7, 20, 28 -> true; default -> false; };
            if (Orchard.collect(day) != open) throw new AssertionError("day " + day);
        }
        System.out.println("PASS regression");
    }
}
