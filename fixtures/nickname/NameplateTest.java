import java.util.*;

public final class NameplateTest {
    public static void main(String[] args) {
        Object actual0 = Nameplate.label("   ", "Lin");
        if (!Objects.equals(actual0, "Lin")) {
            throw new AssertionError("Nameplate case 0: expected " + "Lin" + ", got " + actual0);
        }
        System.out.println("PASS original");
    }
}
