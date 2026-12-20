import java.util.*;

public final class RenewalTest {
    public static void main(String[] args) {
        Object actual0 = Renewal.allowed(3);
        if (!Objects.equals(actual0, true)) {
            throw new AssertionError("Renewal case 0: expected " + true + ", got " + actual0);
        }
        System.out.println("PASS original");
    }
}
