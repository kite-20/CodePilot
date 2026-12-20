/** Independent judge: no calls to the original test or its assertion helper. */
public final class AdmissionRegression {
    public static void main(String[] args) {
        for (int age : new int[]{0, 12, 16, 17, 18, 19, 20, 65, 120}) {
            boolean expected = age >= 18;
            if (Gate.canEnter(age) != expected) {
                throw new AssertionError("admission contract mismatch at age " + age);
            }
        }
        System.out.println("PASS regression");
    }
}
