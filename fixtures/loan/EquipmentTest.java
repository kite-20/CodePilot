import java.util.*;

public final class EquipmentTest {
    public static void main(String[] args) {
        Object actual0 = Equipment.transition("BROKEN", "back");
        if (!Objects.equals(actual0, "BROKEN")) {
            throw new AssertionError("Equipment case 0: expected " + "BROKEN" + ", got " + actual0);
        }
        System.out.println("PASS original");
    }
}
