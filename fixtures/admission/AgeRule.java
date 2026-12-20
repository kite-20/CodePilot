final class AgeRule {
    static boolean allows(int years) {
        return years > 18;
    }

    static boolean allows(String category) {
        return "adult".equals(category);
    }
}
