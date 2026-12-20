final class Gate {
    static boolean canEnter(int age) {
        return AgeRule.allows(age);
    }
}
